"""Offline mechanism check for CPython 3.13. This is not a timing test."""
import email
import functools
import json
import re
from importlib.metadata import _adapters


def once_per_header(message):
    @functools.cache
    def field(raw):
        key = _adapters.FoldedCase(raw)
        values = message.get_all(key) if key in message.multiple_use_keys else message[key]
        if key == 'Keywords':
            values = re.split(r'\s+', values)
        return key.lower().replace('-', '_'), values
    # Keep the original order of assignment, including collisions.
    return dict(map(field, message))


class Counter(_adapters.Message):
    calls = 0

    def get_all(self, *args, **kwargs):
        self.calls += 1
        return super().get_all(*args, **kwargs)


if __name__ == '__main__':
    print('fields  stdlib calls  cached calls  JSON')
    for n in [1, 8, 32, 128, 512]:
        text = 'Metadata-Version: 2.3\nName: demo\nVersion: 1.0\n'
        text += ''.join(f'Requires-Dist: example-{j}>=1\n' for j in range(n))
        msg = Counter(email.message_from_string(text))
        reference = json.dumps(msg.json).encode('utf-8')
        original_calls, msg.calls = msg.calls, 0
        candidate = json.dumps(once_per_header(msg)).encode('utf-8')
        if reference != candidate:
            raise AssertionError('Changed output')
        print(f'{n:6}  {original_calls:12}  {msg.calls:12}  identical')
