"""V1 image provenance and transport evidence; no network, SDK or image recognition.

Header checks establish container identity/dimensions, not full codec validity.
A submitted image and even a valid response do not establish visual understanding.
"""
from copy import deepcopy
from datetime import datetime
import base64
import hashlib
import json
import struct
import uuid

ROLES = {'unspecified', 'drawing', 'sketch', 'photo', 'front', 'top', 'side', 'section', 'detail'}
MAX_IMAGE = 6 * 1024**2


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(value):
    return sha(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode())


def image_info(kind, raw):
    kind = kind.lower().lstrip('.')
    kind = 'jpeg' if kind == 'jpg' else kind
    require(kind in ('png', 'jpeg', 'webp'), '图片支持 PNG、JPEG 或 WebP；不支持的格式请转换后重新添加。')
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_IMAGE, '单张图片需要1字节至6 MB。')
    width = height = None
    if kind == 'png':
        valid = len(raw) >= 33 and raw[:8] == b'\x89PNG\r\n\x1a\n' and raw[8:16] == b'\x00\x00\x00\rIHDR'
        require(valid, 'PNG文件头无效或与声明格式不一致。')
        width, height = struct.unpack('>II', raw[16:24])
        require(width and height, 'PNG尺寸无效。')
    elif kind == 'jpeg':
        require(len(raw) >= 4 and raw[:3] == b'\xff\xd8\xff' and raw[-2:] == b'\xff\xd9', 'JPEG文件头或结束标记无效。')
    else:
        require(len(raw) >= 20 and raw[:4] == b'RIFF' and raw[8:12] == b'WEBP' and
                raw[12:16] in (b'VP8 ', b'VP8L', b'VP8X') and int.from_bytes(raw[4:8], 'little') + 8 == len(raw),
                'WebP容器无效或与声明格式不一致。')
    return dict(mime='image/' + kind, sha256=sha(raw), size=len(raw), width=width, height=height,
                validation='container_header_only')


def images(value):
    rows = value if isinstance(value, list) else [value] if value else []
    require(len(rows) <= 6, '每次最多添加6张图片。')
    result = []
    for row in rows:
        require(isinstance(row, (tuple, list)) and len(row) == 2 and isinstance(row[0], str), '图片传输数据无效。')
        info = image_info(*row)
        result.append((info['mime'].split('/')[1], row[1]))
    require(sum(len(raw) for _, raw in result) <= 12 * 1024**2, '图片合计不能超过12 MB。')
    return result


def ticket(current, previous, role, replaces=None, latest_revision=0):
    require(isinstance(role, str) and role in ROLES, '图片视图角色无效。')
    previous = previous or {}
    same = previous.get('sha') == current['sha']
    source_id = previous.get('source_id') or previous.get('id') or current['id']
    revision = (previous.get('source_revision', 1) if same else
                max(latest_revision, previous.get('source_revision', 1)) + 1) if previous else 1
    extra = dict(source_id=source_id, source_revision=revision, original_sha256=current['sha'],
                 role=role, selected=True, selection='this_request')
    if previous and not same:
        extra['supersedes'] = previous['id']
    if replaces:
        extra['replacement_of'] = replaces
    return dict(current, **extra)


def binding(state):
    active = state.get('draft') or (state.get('history') or [{}])[-1] or {}
    build = active.get('build')
    design = active.get('design')
    return dict(model_id=state.get('id'), project_revision=state.get('revision'),
                model_revision=build or (identity(design) if design else None),
                revision_kind='build' if build else 'proposal' if design else 'empty')


def manifest(state, refs, value):
    packed = images(value)
    rows = [r for r in refs if r['type'].startswith('image/')]
    require(len(rows) == len(packed), '图片来源数量与本轮图片不一致，未发送。')
    selected = []
    for slot, (ref, (kind, raw)) in enumerate(zip(rows, packed), 1):
        info = image_info(kind, raw)
        require(ref['sha'] == info['sha256'], '图片来源摘要与本轮原图不一致，未发送。')
        selected.append(dict(slot=slot, attachment_id=ref['id'], source_id=ref.get('source_id', ref['id']),
                             source_revision=ref.get('source_revision', 1), role=ref.get('role', 'unspecified'),
                             name=ref['name'], selected=True, **info))
    return dict(schema='visual-input-1', **binding(state), images=selected,
                interpretation='unverified', policy='图像按slot顺序附在本次请求中；只有实际附图才算看图输入。未知尺寸和隐藏结构不是事实。')


def request_receipt(profile, data, packed):
    declared = deepcopy(data.get('visual_input') or {})
    rows = declared.get('images') or []
    # A subsequent repair may deliberately be text-only; never imply earlier bytes were resent.
    if packed and rows:
        require(len(rows) == len(packed) and all(r['sha256'] == sha(raw) for r, (_, raw) in zip(rows, packed)),
                '本轮传输图片与所选来源不一致，未发送。')
    if not rows and packed:
        rows = [dict(slot=i, attachment_id=None, source_id=None, source_revision=None,
                     role='unspecified', **image_info(kind, raw)) for i, (kind, raw) in enumerate(packed, 1)]
    if not packed:
        rows = []
    return dict(id=uuid.uuid4().hex, started=datetime.now().isoformat(timespec='seconds'),
                provider_id=profile.id, requested_model=profile.model, format=profile.format,
                configuration=identity([profile.id, profile.base, profile.path, profile.format, profile.model]),
                model_binding={k:declared.get(k) for k in ('model_id', 'project_revision', 'model_revision', 'revision_kind')},
                images=rows, image_count=len(packed), prior_images_not_resent=bool(declared.get('images') and not packed),
                capability=profile.media_capability(), status='prepared', interpretation='unverified', attempts=[])


def inspect_payload(profile, payload, expected):
    """Decode the actual provider envelope and match order and exact bytes before send."""
    fmt = profile.format
    require(fmt in ('chat', 'responses', 'messages'), '图片请求协议无效。')
    messages = payload.get('input' if fmt == 'responses' else 'messages', [])
    blobs = []
    for message in messages:
        content = message.get('content', [])
        if not isinstance(content, list):
            continue
        for part in content:
            tag = part.get('type')
            if tag in ('image_url', 'input_image'):
                url = part['image_url']['url'] if tag == 'image_url' else part['image_url']
                require(isinstance(url, str) and url.startswith('data:image/'), '图片必须使用本轮本地原图编码。')
                header, encoded = url.split(',', 1)
                require(header.endswith(';base64'), '图片编码无效。')
                mime = header[5:-7]
            elif tag == 'image':
                source = part['source']
                require(source.get('type') == 'base64', '图片必须使用本地原图编码。')
                mime, encoded = source['media_type'], source['data']
            else:
                continue
            raw = base64.b64decode(encoded, validate=True)
            blobs.append(dict(mime=mime, sha256=sha(raw), size=len(raw)))
    require(len(blobs) == len(expected) and all((r['mime'], r['sha256'], r['size']) ==
            (e['mime'], e['sha256'], e['size']) for r, e in zip(blobs, expected)), '请求中的图片缺失、顺序或内容发生变化，未发送。')
    wire = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
    return dict(status='prepared', payload_sha256=sha(wire), payload_bytes=len(wire), image_count=len(blobs))
