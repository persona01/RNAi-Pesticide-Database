"""Offline sequence checks: fake connections, no model or database."""
from copy import deepcopy
from pathlib import Path
import sys

import pytest

BACKEND = str(Path(__file__).resolve().parents[2] / 'backend')
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

from services import sequence_service as service


def test_normalization_coordinates_and_provenance():
    candidates = [{'sequence': 'ccAUGCaa', 'evidence_unit_id': 'u1',
                   'source': {'row': 4}, 'evalue': '1e-99'}]
    original = deepcopy(candidates)
    report = service.sequence_similarity_search(' a u g c ', candidates)
    hit = report['results'][0]
    assert (hit['query_start'], hit['query_end']) == (1, 4)
    assert (hit['subject_start'], hit['subject_end']) == (3, 6)
    assert hit['query_align'] == hit['subject_align'] == 'ATGC'
    assert hit['identity'] == hit['query_coverage'] == 100
    assert hit['subject_coverage'] == 50
    assert hit['direction'] == 'forward'
    assert 'evalue' not in hit
    assert report['method']['algorithm'] == 'Smith-Waterman'
    hit['source']['row'] = 9
    assert candidates == original


def test_ambiguity_and_forward_only():
    assert not service.sequence_similarity_search('NNNN', [{'sequence': 'NNNN'}])['results']
    hit = service.sequence_similarity_search('ACNTA', [{'sequence': 'ACNTA'}])['results'][0]
    assert (hit['matches'], hit['identity'], hit['score'], hit['midline']) == (4, 80, 7.5, '||.||')
    assert not service.sequence_similarity_search('AAAA', [{'sequence': 'TTTT'}])['results']


def test_affine_traceback_reproduces_score():
    hit = service.sequence_similarity_search(
        'AAAACCCC', [{'sequence': 'AAAAGGGGCCCC'}],
        match_score=3, mismatch_penalty=-10, gap_open=-2, gap_extend=-0.5,
    )['results'][0]
    assert hit['query_align'] == 'AAAA----CCCC'
    assert hit['subject_align'] == 'AAAAGGGGCCCC'
    assert hit['score'] == 8 * 3 - 2 - 4 * 0.5
    assert hit['gaps'] == 4
    assert hit['query_coverage'] == hit['subject_coverage'] == 100
    assert hit['identity'] == 66.67


def test_bounds_and_partial_scope():
    candidates = [{'sequence': 'ACGT'}] * 3
    scope = service.sequence_similarity_search('ACGT', candidates, max_candidates=1)['scope']
    assert scope['candidates_examined'] == 1
    assert scope['truncated'] and scope['stop_reason'] == 'max_candidates'
    scope = service.sequence_similarity_search('ACGT', candidates, max_dp_cells=20)['scope']
    assert scope['dp_cells'] == 16 and scope['stop_reason'] == 'dp_cell_budget'
    scope = service.sequence_similarity_search('ACGT', candidates, results_count=1)['scope']
    assert scope['results_truncated'] and not scope['truncated']


@pytest.mark.parametrize('kwargs', [
    {'match_score': float('nan')}, {'gap_open': 0}, {'gap_extend': True},
    {'mismatch_penalty': 1}, {'max_candidates': 101}, {'max_dp_cells': 2_000_001},
    {'results_count': 0}, {'sequence_target': 'bad'},
])
def test_invalid_parameters(kwargs):
    with pytest.raises(ValueError):
        service.sequence_similarity_search('ACGT', [], **kwargs)


@pytest.mark.parametrize('query', ['', 'A-C', 'A' * 2001, 17])
def test_invalid_query(query):
    with pytest.raises(ValueError):
        service.sequence_similarity_search(query, [])


class Cursor:
    def __init__(self, rows):
        self.rows = list(rows)

    def fetchall(self):
        return self.rows

    def fetchmany(self, count):
        rows, self.rows = self.rows[:count], self.rows[count:]
        return rows


class Connection:
    def __init__(self):
        self.closed = False
        self.statements = []

    def execute(self, sql, params=()):
        self.statements.append((sql, list(params)))
        if sql.startswith('PRAGMA'):
            return Cursor([{'name': name} for name in ('row_id', 'ID', 'RNA Sequence')])
        return Cursor([{'row_id': 7, 'seq_id': 'record-7', 'sequence': ' a u n '}])

    def close(self):
        self.closed = True


def test_legacy_payload_and_connection_ownership():
    conn = Connection()
    assert service.search_sequences(conn, ' a u n ', ['sigs']) == [{
        'row_id': 7, 'id': 'record-7', 'sequence': 'AUN',
        'sequence_field': 'RNA Sequence', 'sequence_target': 'rna_pesticide',
        'database': 'sigs', 'score': 6, 'identity': 100, 'alignment_length': 3,
        'matches': 3, 'gaps': 0, 'query_start': 1, 'query_end': 3,
        'subject_start': 1, 'subject_end': 3, 'query_align': 'AUN',
        'subject_align': 'AUN', 'midline': '|||', 'evalue': '1.41e-01',
    }]
    assert not conn.closed


def test_database_report_limit_and_visibility(monkeypatch):
    def visible(where, params, table):
        where.append('visible = ?')
        params.append(1)
    monkeypatch.setattr(service, 'append_visible_row_filter', visible)
    conn = Connection()
    report = service.sequence_similarity_search('AT', conn=conn, databases=['sigs'])
    sql, params = conn.statements[-1]
    assert 'visible = ?' in sql and 'ORDER BY row_id LIMIT ?' in sql
    assert params == [1, 101]
    assert report['scope']['databases'] == ['sigs']
    assert not conn.closed


@pytest.mark.parametrize('fail', [False, True])
def test_route_envelope_and_connection_cleanup(monkeypatch, fail):
    from flask import Flask
    from api import sequence_routes as routes
    conn = Connection()
    monkeypatch.setattr(routes, 'get_db', lambda: conn)
    if fail:
        def error(*args, **kwargs):
            raise RuntimeError('test failure')
        monkeypatch.setattr(routes, 'search_sequences', error)
    app = Flask(__name__)
    app.register_blueprint(routes.sequence_bp)
    response = app.test_client().post('/blastn', json={
        'querySequence': 'aun', 'selectedDatabases': ['sigs'],
    })
    assert response.status_code == (500 if fail else 200)
    if not fail:
        assert response.json == {'data': service.search_sequences(Connection(), 'aun', ['sigs'])}
    assert conn.closed
