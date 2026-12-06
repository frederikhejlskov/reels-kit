#!/usr/bin/env python3
"""Make word-timed SRT cues and print each cue's active word index."""
import argparse
import json
import math
import re
import sys
from pathlib import Path


def timestamp(seconds):
    ms = round(seconds * 1000)
    hours, ms = divmod(ms, 3600000)
    minutes, ms = divmod(ms, 60000)
    seconds, ms = divmod(ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{ms:03d}"


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def main():
    parser = Parser(add_help=False)
    parser.add_argument('words')
    parser.add_argument('out')
    parser.add_argument('--group', type=int, default=3)
    try:
        args = parser.parse_args()
        if not 1 <= args.group <= 3:
            raise ValueError('group must be 1 to 3')
        data = json.loads(Path(args.words).read_text(encoding='utf-8'))
        words = data.get('words') if isinstance(data, dict) else data
        if not isinstance(words, list) or not words:
            raise ValueError('words must be a nonempty list')
        clean = []
        for word in words:
            if not isinstance(word, dict):
                raise ValueError('invalid word')
            text, start, end = word['text'], word['start'], word['end']
            if (not isinstance(text, str) or not text.strip() or
                    '\n' in text or '\r' in text or
                    any(isinstance(x, bool) or not isinstance(x, (int, float))
                        or not math.isfinite(x) for x in (start, end)) or
                    start < 0 or end < start or
                    (clean and start < clean[-1][2])):
                raise ValueError('invalid word or timing')
            clean.append((text.strip(), start, end))
        i = 0
        while i < len(clean):
            text, start, end = clean[i]
            if end != start:
                i += 1
                continue
            j = i
            while j < len(clean) and clean[j][1] == start:
                j += 1
            # A word with an end at this same start shares the available
            # interval with the zero-length words before it.
            has_end = clean[j - 1][2] > start
            if has_end:
                boundary = clean[j - 1][2]
            elif j < len(clean):
                boundary = min(clean[j][1], start + 0.5 * (j - i))
            else:
                boundary = start + 0.1 * (j - i)
            step = (boundary - start) / (j - i)
            for k in range(i, j):
                word_text, _, _ = clean[k]
                clean[k] = (word_text, start + step * (k - i),
                            start + step * (k - i + 1))
            i = j
        groups = []
        for word in clean:
            if (not groups or len(groups[-1]) == args.group or
                    word[1] - groups[-1][-1][2] > 0.6 or
                    re.search(r'[.!?][\"\'\u2019\u201d)]*$', groups[-1][-1][0])):
                groups.append([])
            groups[-1].append(word)
        cues, indices = [], []
        for group_no, group in enumerate(groups):
            text = ' '.join(word[0] for word in group)
            for index, word in enumerate(group):
                if index + 1 < len(group):
                    end = group[index + 1][1]
                elif group_no + 1 < len(groups):
                    end = min(word[2] + 0.5, groups[group_no + 1][0][1])
                else:
                    end = word[2]
                if round(end * 1000) <= round(word[1] * 1000):
                    raise ValueError('word timing is shorter than one millisecond')
                cues.append(f'{len(cues) + 1}\n{timestamp(word[1])} --> '
                            f'{timestamp(end)}\n{text}\n')
                indices.append(str(index))
        Path(args.out).write_text('\n'.join(cues), encoding='utf-8')
        print(' '.join(indices))
        return 0
    except (ValueError, KeyError, TypeError, OSError, UnicodeError) as exc:
        print(f'Invalid captions input: {str(exc).splitlines()[0]}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
