NEXT_STEP_TITLE = "Next step"
IN_FLIGHT_TITLE = "In flight"
LEARNED_TITLE = "Learned"


def section_body(lines, header):
    marker = "## {}".format(header)
    if marker not in lines:
        return []
    start = lines.index(marker) + 1
    end = start
    while end < len(lines) and not lines[end].startswith("## "):
        end += 1
    body = lines[start:end]
    while body and not body[-1].strip():
        body.pop()
    return body
