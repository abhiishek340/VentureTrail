"""What the browser can ask for. Each function takes a project and plain JSON."""
from . import stages, views


def state(project, query):
    """Everything the main views need, from one snapshot."""
    ledger = project.ledger
    selected = ledger.project()
    if not selected:
        return dict(projects=ledger.projects(), project=None)
    rows, day = ledger.rows(), ledger.today()
    states = project.states(rows)
    where, advice = stages.suggest(selected["path"], rows, states)
    return dict(projects=ledger.projects(), project=selected, day=day.isoformat(), today=views.today(rows, states, day),
                next=dict(record=where, advice=advice))


READS = dict(state=state)
WRITES = {}
