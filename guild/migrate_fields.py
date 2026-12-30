from guild import sanitize

LABEL_MAX_LENGTH = 100


def one_line(value):
    return " ".join(sanitize.strip_control_sequences(value).split())


def cut(value, limit):
    return value if len(value) <= limit else value[: limit - 1] + "…"


class Trimmer:
    def __init__(self, review):
        self._review = review

    def line(self, where, value, limit):
        return None if value is None else self._cut(where, one_line(value), limit)

    def block(self, where, value, limit):
        return None if value is None else self._cut(where, sanitize.strip_control_sequences(value), limit)

    def _cut(self, where, value, limit):
        if len(value) > limit:
            self._review.append(f"{where} was cut to {limit} characters; the full text is in the package")
        return cut(value, limit)
