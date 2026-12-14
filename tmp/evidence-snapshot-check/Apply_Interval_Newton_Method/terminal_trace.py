"""Readable exact matrix output for Interval Newton calculations."""


def scalar(value):
    if hasattr(value, 'lo'):
        return f'[{value.lo}, {value.hi}]'
    return str(value)


def matrix(label, rows):
    print(label, flush=True)
    cells = [[scalar(value) for value in row] for row in rows]
    if not cells:
        print('[]', flush=True)
        return
    widths = [max(len(row[j]) for row in cells) for j in range(len(cells[0]))]
    for row in cells:
        print('[ ' + '  '.join(value.ljust(widths[j]) for j, value in enumerate(row)) + ' ]', flush=True)


def vector(label, values):
    matrix(label, [[value] for value in values])
