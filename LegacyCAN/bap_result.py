"""Evaluate guest BAP evidence separately from the scripted virtual peer."""
import re
from pathlib import Path


def evaluate(console, serial):
    outcomes = {}
    for unit, function, can_id, page in [(49, 21, '66c', 0), (50, 17, '67d', 1)]:
        sent = re.findall(r'DCAN done id=' + can_id + r' ', serial)
        commits = re.findall(r'Guest BAP display page=%d .*? texts=(\d+) rects=(\d+) errors=(\d+)' % page, serial)
        outcomes[unit] = dict(
            registered=f'LAB-BAP unit {unit} ' in console,
            queried=f'LAB-BAP call getBAPState {unit}' in console,
            rejected=f'LAB-BAP call requestError {unit} {function} ' in console or f'lsgID = {unit}, fctID = {function} shall not be called' in console,
            property_output=bool(re.search(r'LAB-BAP call request(?:ByteSequence)? %d %d ' % (unit,function),console)),
            tx=len(sent), draws=len(commits),
            errors=sum(int(x[2]) for x in commits))
    return outcomes


if __name__ == '__main__':
    import sys
    folder=Path(sys.argv[1])
    print(evaluate(*[(folder/name).read_text(errors='replace') for name in ('console.txt','j5.log')]))
