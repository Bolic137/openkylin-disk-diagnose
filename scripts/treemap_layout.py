"""Area-preserving binary treemap layout and explicit remainder aggregation."""
def visible_children(node, limit=80):
    children = sorted((item for item in node.get('children', []) if item['bytes'] > 0), key=lambda item: (-item['bytes'], item['path']))[:limit]
    remaining = node['bytes'] - sum(item['bytes'] for item in children)
    if remaining > 0:
        children = children + [{'path': '', 'kind': 'other', 'bytes': remaining, 'name': '其他 / 未展开内容'}]
    return children


def layout(items, x, y, width, height):
    items = [item for item in items if item['bytes'] > 0]
    if not items or width <= 0 or height <= 0:
        return []
    if len(items) == 1:
        return [(items[0], (x, y, width, height))]
    total = sum(item['bytes'] for item in items)
    running, split, best = 0, 1, total
    for index, item in enumerate(items[:-1], 1):
        running += item['bytes']
        distance = abs(running - total / 2)
        if distance < best:
            best, split = distance, index
        if running >= total / 2:
            break
    ratio = sum(item['bytes'] for item in items[:split]) / total
    if width >= height:
        first = width * ratio
        return layout(items[:split], x, y, first, height) + layout(items[split:], x + first, y, width - first, height)
    first = height * ratio
    return layout(items[:split], x, y, width, first) + layout(items[split:], x, y + first, width, height - first)
