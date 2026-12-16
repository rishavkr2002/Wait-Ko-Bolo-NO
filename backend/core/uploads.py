"""Secure file upload helpers and content validators for WKBN."""

from __future__ import annotations

import os
import re
import uuid
import xml.etree.ElementTree as ET

from rest_framework import serializers

ALLOWED_LOGO_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.svg'}
MAX_LOGO_BYTES = 2 * 1024 * 1024
MAX_SVG_BYTES = 512 * 1024

FORBIDDEN_SVG_TAGS = {
    'script',
    'foreignobject',
    'iframe',
    'object',
    'embed',
    'applet',
    'meta',
    'link',
    'base',
}
DANGEROUS_URI_PATTERN = re.compile(
    r'(javascript:|vbscript:|data\s*:\s*text/html)', re.IGNORECASE
)


def organization_logo_upload_path(instance, filename: str) -> str:
    """Generate a non-guessable UUID filename in an isolated logo directory."""
    _, ext = os.path.splitext((filename or '').lower())
    if ext not in ALLOWED_LOGO_EXTENSIONS:
        ext = '.png'
    return f'organization_logos/{uuid.uuid4().hex}{ext}'


def _strip_xml_ns(tag: str) -> str:
    if '}' in tag:
        return tag.split('}', 1)[1].lower()
    return tag.lower()


def _validate_safe_svg(raw_bytes: bytes) -> None:
    if len(raw_bytes) > MAX_SVG_BYTES:
        raise serializers.ValidationError(
            'SVG logo size must not exceed 512 KB.'
        )
    try:
        text = raw_bytes.decode('utf-8')
    except UnicodeDecodeError:
        raise serializers.ValidationError('SVG logo must be valid UTF-8 XML.')

    lowered = text.lower()
    if '<!doctype' in lowered or '<!entity' in lowered:
        raise serializers.ValidationError(
            'SVG logos cannot contain DOCTYPE or XML ENTITY declarations.'
        )

    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        raise serializers.ValidationError('Uploaded SVG file is malformed XML.')

    if _strip_xml_ns(root.tag) != 'svg':
        raise serializers.ValidationError('Uploaded SVG root element must be <svg>.')

    for elem in root.iter():
        tag_name = _strip_xml_ns(elem.tag)
        if tag_name in FORBIDDEN_SVG_TAGS:
            raise serializers.ValidationError(
                f'Uploaded SVG contains disallowed <{tag_name}> element.'
            )
        if elem.text and DANGEROUS_URI_PATTERN.search(elem.text):
            raise serializers.ValidationError(
                'Uploaded SVG contains disallowed active script URI content.'
            )
        for attr_name, attr_val in elem.attrib.items():
            clean_attr = _strip_xml_ns(attr_name)
            if clean_attr.startswith('on'):
                raise serializers.ValidationError(
                    'Uploaded SVG cannot contain inline event handler attributes.'
                )
            val_str = str(attr_val or '')
            if DANGEROUS_URI_PATTERN.search(val_str):
                raise serializers.ValidationError(
                    'Uploaded SVG contains disallowed script URI attributes.'
                )
            if clean_attr in ('href', 'src') and val_str.strip().startswith(
                ('http://', 'https://', '//')
            ):
                raise serializers.ValidationError(
                    'Uploaded SVG cannot reference external remote resources.'
                )


def validate_uploaded_logo_file(uploaded_file):
    """Validate uploaded logo extension, file size, and actual file header/contents."""
    if not uploaded_file:
        return uploaded_file

    _, ext = os.path.splitext((uploaded_file.name or '').lower())
    if ext not in ALLOWED_LOGO_EXTENSIONS:
        raise serializers.ValidationError(
            'Logo must be a PNG, JPG, JPEG, WEBP, GIF, or SVG image.'
        )
    if uploaded_file.size <= 0:
        raise serializers.ValidationError('Uploaded logo file cannot be empty.')
    if uploaded_file.size > MAX_LOGO_BYTES:
        raise serializers.ValidationError(
            'Logo file size must not exceed 2 MB.'
        )

    pos = uploaded_file.tell() if hasattr(uploaded_file, 'tell') else 0
    try:
        uploaded_file.seek(0)
        raw_bytes = uploaded_file.read(MAX_LOGO_BYTES + 1)
    finally:
        if hasattr(uploaded_file, 'seek'):
            uploaded_file.seek(pos)

    if len(raw_bytes) > MAX_LOGO_BYTES:
        raise serializers.ValidationError('Logo file size must not exceed 2 MB.')

    if ext == '.png':
        if not raw_bytes.startswith(b'\x89PNG\r\n\x1a\n'):
            raise serializers.ValidationError(
                'Uploaded PNG file header does not match valid PNG format.'
            )
    elif ext in ('.jpg', '.jpeg'):
        if not raw_bytes.startswith(b'\xff\xd8\xff'):
            raise serializers.ValidationError(
                'Uploaded JPEG file header does not match valid JPEG format.'
            )
    elif ext == '.gif':
        if not (raw_bytes.startswith(b'GIF87a') or raw_bytes.startswith(b'GIF89a')):
            raise serializers.ValidationError(
                'Uploaded GIF file header does not match valid GIF format.'
            )
    elif ext == '.webp':
        if len(raw_bytes) < 12 or raw_bytes[:4] != b'RIFF' or raw_bytes[8:12] != b'WEBP':
            raise serializers.ValidationError(
                'Uploaded WEBP file header does not match valid WEBP format.'
            )
    elif ext == '.svg':
        _validate_safe_svg(raw_bytes)

    return uploaded_file
