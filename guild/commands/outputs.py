from guild import identity, outputs


def _owner(conn, session_id):
    identity.refuse_retired(conn, session_id)
    adventurer = identity.resolve_adventurer(conn, session_id)
    if adventurer is not None:
        return outputs.adventurer_owner(adventurer["id"]), adventurer["project"]
    binding = identity.require_binding(conn, session_id)
    return binding["party"], binding["project"]


def path(ctx):
    owner, project = _owner(ctx.conn, ctx.session_id)
    directory = outputs.owner_dir(outputs.base_dir(), project, owner)
    directory.mkdir(parents=True, exist_ok=True)
    return str(directory)


def _size(size):
    return "{} B".format(size) if size < 1024 else "{:.0f} KB".format(size / 1024)


def list_lines(project, owner):
    base = outputs.base_dir()
    lines = []
    for project_name, owner_name, directory in outputs.owner_dirs(base):
        if project not in (None, project_name) or owner not in (None, owner_name):
            continue
        found = outputs.files(directory)
        lines.append("{}/{} · {} file(s) · {}".format(project_name, owner_name, len(found), directory))
        lines.extend("  {} ({})".format(entry["name"], _size(entry["size"])) for entry in found)
    return lines or ["no output folders in {}".format(base)]
