"""Count recorded outcomes rather than assuming a successful call moved a file."""
def run_batch(rows, preview, store, cancelled=lambda: False):
    result = {'succeeded': 0, 'failed': 0, 'cancelled': 0, 'moved_bytes': 0, 'details': []}
    for index, row in enumerate(rows):
        if cancelled():
            result['cancelled'] = len(rows) - index
            break
        try:
            record_id = store.trash(row, preview['root'], preview['days'], preview['minimum'])
            record = store.record(record_id)
            if record and record['state'] in ('trashed', 'system-trash'):
                result['succeeded'] += 1
                result['moved_bytes'] += row['bytes']
            else:
                raise ValueError(record['message'] if record else '未找到操作记录，请在系统回收站核对。')
        except Exception as exc:
            result['failed'] += 1
            result['details'].append('{}：{}'.format(row['path'], exc))
    return result
