from flask import Blueprint, current_app, request, jsonify
from collections import defaultdict
from itertools import product
import hashlib
import json
import logging
import re
import threading
from config import VALID_TABLES
from database import get_db
from services.bounded_cache import BoundedLRUDict
from services.data_exposure_policy import append_visible_row_filter, cache_scope_suffix, safe_error_message

stats_bp = Blueprint('stats', __name__)

# Per-worker cache for homepage aggregates. Bounded because the sankey variant
# keys are derived from request parameters.
STATS_CACHE = BoundedLRUDict(max_entries=64)
MAX_SANKEY_FIELDS = 4

# The home page asks for three aggregates. They are computed together, served
# from one response, and revalidated with an ETag so a repeat visitor gets 304.
CACHE_MAX_AGE_SECONDS = 60
_WARM_LOCK = threading.Lock()
_WARM_STARTED = False


def _visible_sql(table, *, prefix='WHERE'):
    parts = []
    params = []
    append_visible_row_filter(parts, params, table)
    if not parts:
        return '', []
    return f' {prefix} {parts[0]}', params


def _empty_home_stats():
    return {
        'leftTopChartData': [],
        'rightBottomChartData': [],
        'speciesData': [],
    }


def _split_cell_values(value, split=True):
    if value is None:
        return []

    text = str(value).strip()
    if not text or text.upper() == 'N/A':
        return []

    if not split:
        return [text]

    return [
        item.strip()
        for item in re.split(r'[;,]', text)
        if item.strip() and item.strip().upper() != 'N/A'
    ]


def _normalize_sankey_efficiency(value):
    if not value:
        return 'Other'

    text = str(value).strip().lower()
    if text.startswith('high'):
        return 'High'
    if text.startswith('medium'):
        return 'Medium'
    if text.startswith('low'):
        return 'Low'
    return 'Other'


def normalize_gene_type(val):
    if not val:
        return 'Other'

    s = str(val).lower()
    for char in ['[', ']', "'", '"']:
        s = s.replace(char, '')
    s = s.strip()
    if not s:
        return 'Other'

    core_exact = [
        'Immunity', 'Stress response', 'Digestion', 'Sex determination', 'Reproduction',
        'Morphology development', 'Cuticle', 'Circadian', 'Nervous system', 'Sensory system',
        'Metabolism', 'Metamorphosis', 'Transporter', 'Cellular function', 'Cellular structure', 'RNAi'
    ]
    for c in core_exact:
        if c.lower() in s:
            return c

    if 'immun' in s:
        return 'Immunity'
    if 'stress' in s:
        return 'Stress response'
    if 'digest' in s or 'gut' in s:
        return 'Digestion'
    if 'sex' in s:
        return 'Sex determination'
    if 'reproduct' in s or 'fecund' in s or 'ovar' in s:
        return 'Reproduction'
    if 'morpholog' in s or 'develop' in s or 'growth' in s:
        return 'Morphology development'
    if 'cuticle' in s or 'chitin' in s:
        return 'Cuticle'
    if 'circadian' in s or 'clock' in s:
        return 'Circadian'
    if 'nerv' in s or 'synap' in s or 'neuro' in s:
        return 'Nervous system'
    if 'sensor' in s or 'olfact' in s or 'odor' in s or 'vision' in s:
        return 'Sensory system'
    if 'metabol' in s or 'biosynthe' in s or 'energy' in s:
        return 'Metabolism'
    if 'metamorph' in s or 'molt' in s or 'pupa' in s:
        return 'Metamorphosis'
    if 'transport' in s or 'carrier' in s or 'channel' in s or 'pump' in s:
        return 'Transporter'
    if 'cell cycle' in s or 'apoptosis' in s or 'autophagy' in s or 'proliferat' in s:
        return 'Cellular function'
    if 'cytoskeleton' in s or 'actin' in s or 'tubulin' in s or 'membrane' in s:
        return 'Cellular structure'
    if 'dicer' in s or 'argonaute' in s or 'sirna' in s:
        return 'RNAi'
    return 'Other'


def _normalize_sankey_value(field, value, table_name=None):
    if field == 'Pesticide Type':
        return [table_name.upper()] if table_name else []

    if field == 'Pest Order':
        return _split_cell_values(value, split=True)

    if field in ('Knockdown Efficiency', 'Target Pest Survival', 'RNAi Efficiency on Phenotype'):
        return [_normalize_sankey_efficiency(value)]

    if field == 'Gene Type':
        return [normalize_gene_type(value)]

    return _split_cell_values(value, split=False)


def _sankey_value_sort_key(field, value):
    pesticide_order = {
        'SIGS': 0,
        'HIGS': 1,
        'MIGS': 2,
        'VIGS': 3,
        'OTHERS': 4,
    }

    efficiency_order = {
        'High': 0,
        'Medium': 1,
        'Low': 2,
        'Other': 3,
    }

    if field == 'Pesticide Type':
        return (0, pesticide_order.get(value.upper(), len(pesticide_order)), value.lower())

    if field in ('Pest Order', 'Gene Type'):
        return (1, value.lower())

    if field in ('Knockdown Efficiency', 'Target Pest Survival', 'RNAi Efficiency on Phenotype'):
        return (2, efficiency_order.get(value, 4), value)

    return (3, value.lower())


def _collect_home_stats(conn=None):
    cache_key = f"home:{cache_scope_suffix()}"
    if cache_key in STATS_CACHE:
        return STATS_CACHE[cache_key]

    table_configs = [
        {'label': 'SIGS', 'table': 'sigs'},
        {'label': 'HIGS', 'table': 'higs'},
        {'label': 'MIGS', 'table': 'migs'},
        {'label': 'VIGS', 'table': 'vigs'},
        {'label': 'Others', 'table': 'others'},
    ]

    left_labels = [
        {'label': 'Target Pest', 'columns': ['Target Pest']},
        {'label': 'Pest Order', 'columns': ['Pest Order']},
        {'label': 'Target Gene', 'columns': ['Target Gene']},
        {'label': 'Entry', 'columns': ['ID']},
        {'label': 'Reference', 'columns': ['Reference']},
    ]

    order_to_species = defaultdict(set)
    left_value_sets = {item['label']: set() for item in left_labels}
    right_counts = []

    own_connection = conn is None
    if own_connection:
        conn = get_db()
    try:
        total_entries = 0

        for config in table_configs:
            table = config['table']
            cursor = conn.execute(f'PRAGMA table_info({table})')
            columns = [row['name'] for row in cursor.fetchall()]
            column_set = set(columns)

            visible_where, visible_params = _visible_sql(table)
            row_count = conn.execute(f'SELECT COUNT(*) AS cnt FROM {table}{visible_where}', visible_params).fetchone()['cnt']
            total_entries += row_count
            right_counts.append({'label': config['label'], 'count': row_count})

            if 'Target Pest' in column_set and 'Pest Order' in column_set:
                visible_and, visible_params = _visible_sql(table, prefix='AND')
                pest_rows = conn.execute(
                    f'SELECT "Target Pest", "Pest Order" FROM {table} '
                    f'WHERE "Target Pest" IS NOT NULL AND "Target Pest" != "" '
                    f'AND "Pest Order" IS NOT NULL AND "Pest Order" != ""'
                    f'{visible_and}',
                    visible_params,
                ).fetchall()

                for row in pest_rows:
                    pests = _split_cell_values(row['Target Pest'], split=True)
                    orders = _split_cell_values(row['Pest Order'], split=True)

                    for order in orders:
                        for pest in pests:
                            order_to_species[order].add(pest)

            relevant_columns = [item['label'] for item in left_labels if item['label'] in column_set]
            if not relevant_columns:
                continue

            select_sql = ', '.join([f'"{column}"' for column in relevant_columns])
            visible_where, visible_params = _visible_sql(table)
            rows = conn.execute(f'SELECT {select_sql} FROM {table}{visible_where}', visible_params).fetchall()

            for row in rows:
                for column in relevant_columns:
                    split_values = _split_cell_values(row[column], split=(column != 'Reference'))
                    left_value_sets[column].update(split_values)

        left_counts = [
            {'label': item['label'], 'count': total_entries if item['label'] == 'Entry' else len(left_value_sets[item['label']])}
            for item in left_labels
        ]

        max_left = max((item['count'] for item in left_counts), default=0)
        max_right = max((item['count'] for item in right_counts), default=0)

        def _chart_width(count, max_count):
            if not max_count:
                return '20%'
            min_width = 20
            max_width = 85
            ratio = max(0, min(count / max_count, 1))
            return f"{round(min_width + ratio * (max_width - min_width))}%"

        home_stats = {
            'leftTopChartData': [
                {
                    **item,
                    'width': _chart_width(item['count'], max_left),
                }
                for item in left_counts
            ],
            'rightBottomChartData': [
                {
                    **item,
                    'width': _chart_width(item['count'], max_right),
                }
                for item in right_counts
            ],
            'speciesData': [
                {'name': name, 'value': len(species_set)}
                for name, species_set in sorted(
                    order_to_species.items(),
                    key=lambda item: len(item[1]),
                    reverse=True
                )
            ],
        }

        STATS_CACHE[cache_key] = home_stats
        return home_stats
    finally:
        if own_connection:
            conn.close()


def _collect_pest_stats(conn=None):
    cache_key = f"pests:{cache_scope_suffix()}"
    if cache_key in STATS_CACHE:
        return STATS_CACHE[cache_key]

    own_connection = conn is None
    if own_connection:
        conn = get_db()
    try:
        order_to_species = {}

        for table in VALID_TABLES:
            cursor = conn.execute(f'PRAGMA table_info({table})')
            columns = [row['name'] for row in cursor.fetchall()]

            if 'Pest Order' not in columns or 'Target Pest' not in columns:
                continue

            visible_and, visible_params = _visible_sql(table, prefix='AND')
            rows = conn.execute(
                f'SELECT "Pest Order", "Target Pest" FROM {table} '
                f'WHERE "Pest Order" IS NOT NULL AND "Pest Order" != "" '
                f'AND "Target Pest" IS NOT NULL AND "Target Pest" != ""'
                f'{visible_and}',
                visible_params,
            ).fetchall()

            for row in rows:
                orders = [o.strip() for o in str(row[0]).split(',')]
                pests = [p.strip() for p in str(row[1]).split(',')]

                for o in orders:
                    if not o or ';' in o:
                        continue
                    if o not in order_to_species:
                        order_to_species[o] = set()
                    for p in pests:
                        if p:
                            order_to_species[o].add(p)

        result = [
            {'name': name, 'value': len(species_set)}
            for name, species_set in order_to_species.items()
        ]

        result.sort(key=lambda x: x['value'], reverse=True)
        final_result = result[:20]
        STATS_CACHE[cache_key] = final_result
        return final_result
    finally:
        if own_connection:
            conn.close()


@stats_bp.route('/stats/pests', methods=['GET'])
def pest_stats():
    """获取 Pest Order 统计数据"""
    return _cached_json({'data': _collect_pest_stats()})


def _collect_gene_stats(conn=None):
    cache_key = f"genes:{cache_scope_suffix()}"
    if cache_key in STATS_CACHE:
        return STATS_CACHE[cache_key]

    own_connection = conn is None
    if own_connection:
        conn = get_db()
    try:
        gene_type_to_genes = {}

        for table in VALID_TABLES:
            cursor = conn.execute(f'PRAGMA table_info({table})')
            columns = [row['name'] for row in cursor.fetchall()]

            if 'Gene Type' not in columns or 'Target Gene' not in columns:
                continue

            visible_and, visible_params = _visible_sql(table, prefix='AND')
            rows = conn.execute(
                f'SELECT "Gene Type", "Target Gene" FROM {table} '
                f'WHERE "Gene Type" IS NOT NULL AND "Gene Type" != "" '
                f'AND "Target Gene" IS NOT NULL AND "Target Gene" != ""'
                f'{visible_and}',
                visible_params,
            ).fetchall()

            for row in rows:
                gene_types = [g.strip() for g in str(row[0]).split(',')]
                target_genes = [g.strip() for g in str(row[1]).split(',')]

                for gene_type in gene_types:
                    if not gene_type:
                        continue
                    if gene_type not in gene_type_to_genes:
                        gene_type_to_genes[gene_type] = set()
                    for target_gene in target_genes:
                        if target_gene:
                            gene_type_to_genes[gene_type].add(target_gene)

        result = [
            {'name': name, 'value': len(genes_set)}
            for name, genes_set in gene_type_to_genes.items()
        ]

        result.sort(key=lambda x: x['value'], reverse=True)
        final_result = result[:20]
        STATS_CACHE[cache_key] = final_result
        return final_result
    finally:
        if own_connection:
            conn.close()


@stats_bp.route('/stats/genes', methods=['GET'])
def gene_stats():
    """Aggregate unique Target Gene counts by Gene Type."""
    return _cached_json({'data': _collect_gene_stats()})


def _collect_homepage_payload(conn=None):
    """The three aggregates the home page needs, computed over one connection."""
    cache_key = f"homepage:{cache_scope_suffix()}"
    if cache_key in STATS_CACHE:
        return STATS_CACHE[cache_key]

    own_connection = conn is None
    if own_connection:
        conn = get_db()
    try:
        payload = {
            'home': _collect_home_stats(conn),
            'pests': _collect_pest_stats(conn),
            'genes': _collect_gene_stats(conn),
        }
    finally:
        if own_connection:
            conn.close()
    STATS_CACHE[cache_key] = payload
    return payload


def _cached_json(payload, max_age=CACHE_MAX_AGE_SECONDS):
    """Return JSON with a validator so repeat visits cost one 304, not one query."""
    response = jsonify(payload)
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode('utf-8')
    # Weak: the body on the wire is compressed, and the same payload can be sent
    # with or without gzip depending on the client.
    response.set_etag(hashlib.sha256(raw).hexdigest()[:32], weak=True)
    response.cache_control.public = True
    response.cache_control.max_age = max_age
    return response.make_conditional(request)


@stats_bp.route('/stats/homepage', methods=['GET'])
def homepage_stats():
    """Everything the landing page draws, in one request."""
    try:
        return _cached_json(_collect_homepage_payload())
    except Exception as exc:
        current_app.logger.exception('Failed to collect homepage stats: %s', exc)
        return jsonify({**_empty_home_stats(), 'error': safe_error_message(exc)}), 503


def warm_homepage_cache():
    """Compute the landing page aggregates once per process.

    Facet warm-up in ``scripts.init_runtime`` runs in its own short-lived
    process, so it cannot fill a worker's in-memory cache. Each worker calls
    this from a background thread on its first request instead.
    """
    global _WARM_STARTED
    with _WARM_LOCK:
        if _WARM_STARTED:
            return False
        _WARM_STARTED = True
    try:
        _collect_homepage_payload()
    except Exception:
        logging.getLogger(__name__).exception('homepage stats warm-up failed')
    return True


@stats_bp.route('/stats/home', methods=['GET'])
def home_stats():
    """Home page aggregated statistics in a single response."""
    try:
        return _cached_json(_collect_home_stats())
    except Exception as exc:
        current_app.logger.exception('Failed to collect homepage stats: %s', exc)
        return jsonify({**_empty_home_stats(), 'error': safe_error_message(exc)}), 503


@stats_bp.route('/stats/radial-tree', methods=['GET'])
def radial_tree_stats():
    """获取 Target Pest 的系统发育树层级数据"""
    cache_key = f"radial_tree:{cache_scope_suffix()}"
    if cache_key in STATS_CACHE:
        return jsonify(STATS_CACHE[cache_key])

    conn = get_db()
    try:
        hierarchy = {}

        for table in VALID_TABLES:
            cursor = conn.execute(f'PRAGMA table_info({table})')
            columns = [row['name'] for row in cursor.fetchall()]

            if 'Pest Order' not in columns or 'Target Pest' not in columns:
                continue

            visible_and, visible_params = _visible_sql(table, prefix='AND')
            rows = conn.execute(
                f'SELECT "Pest Order", "Target Pest" FROM {table} '
                f'WHERE "Pest Order" IS NOT NULL AND "Pest Order" != "" '
                f'AND "Target Pest" IS NOT NULL AND "Target Pest" != ""'
                f'{visible_and}',
                visible_params,
            ).fetchall()

            for row in rows:
                orders = [o.strip() for o in str(row[0]).split(',')]
                pests = [p.strip() for p in str(row[1]).split(',')]

                for o in orders:
                    if not o:
                        continue
                    if o not in hierarchy:
                        hierarchy[o] = {}

                    for p in pests:
                        if not p:
                            continue
                        hierarchy[o][p] = hierarchy[o].get(p, 0) + 1

        tree_children = []
        for order_name, species_dict in hierarchy.items():
            if order_name.lower() in ['unknown', 'other']:
                continue

            order_children = []
            for species_name, count in species_dict.items():
                order_children.append({
                    'name': species_name,
                    'value': count
                })

            order_children.sort(key=lambda x: x['value'], reverse=True)

            tree_children.append({
                'name': order_name,
                'children': order_children
            })

        tree_children.sort(key=lambda x: len(x['children']), reverse=True)

        tree_data = {
            'name': 'Insecta / Target Pests',
            'children': tree_children
        }
        STATS_CACHE[cache_key] = tree_data

        return jsonify(tree_data)
    finally:
        conn.close()


@stats_bp.route('/stats/sankey', methods=['GET'])
def sankey_stats():
    """获取桑基图统计数据"""
    fields_str = request.args.get('fields', '')
    if not fields_str:
        return jsonify({'nodes': [], 'links': []})

    fields_list = [f.strip() for f in fields_str.split(',') if f.strip()]
    fields_list = list(dict.fromkeys(fields_list))
    if len(fields_list) < 2:
        return jsonify({'nodes': [], 'links': []})
    if len(fields_list) > MAX_SANKEY_FIELDS:
        return jsonify({'error': f'At most {MAX_SANKEY_FIELDS} sankey fields are supported'}), 400

    cache_key = f"sankey_v2_{cache_scope_suffix()}_{','.join(fields_list)}"
    if cache_key in STATS_CACHE:
        return jsonify(STATS_CACHE[cache_key])

    conn = get_db()
    try:
        links_dict = defaultdict(int)
        node_counts = defaultdict(int)
        field_index = {field: idx for idx, field in enumerate(fields_list)}
        efficiency_fields = {'Knockdown Efficiency', 'Target Pest Survival', 'RNAi Efficiency on Phenotype'}

        for table in VALID_TABLES:
            cursor = conn.execute(f'PRAGMA table_info({table})')
            columns = [row['name'] for row in cursor.fetchall()]

            db_fields = [f for f in fields_list if f != 'Pesticide Type']
            missing = [f for f in db_fields if f not in columns]
            if missing:
                continue

            cols_sql = ", ".join([f'"{f}"' for f in db_fields]) if db_fields else "1"
            visible_where, visible_params = _visible_sql(table)
            rows = conn.execute(f'SELECT {cols_sql} FROM {table}{visible_where}', visible_params).fetchall()

            for row in rows:
                field_values = []
                for f in fields_list:
                    if f == 'Pesticide Type':
                        values = _normalize_sankey_value(f, None, table)
                    else:
                        values = _normalize_sankey_value(f, row[f], table)

                    values = [v for v in values if v and str(v).strip()]
                    if not values:
                        field_values = []
                        break
                    field_values.append(values)

                if len(field_values) != len(fields_list):
                    continue

                for combo in product(*field_values):
                    vals = [f"{field}: {value}" for field, value in zip(fields_list, combo)]
                    for node_name in vals:
                        node_counts[node_name] += 1

                    for i in range(len(vals) - 1):
                        source = vals[i]
                        target = vals[i + 1]
                        links_dict[(source, target)] += 1

        def _node_sort_key(node_name):
            field_name, sep, value_name = node_name.partition(': ')
            if not sep:
                field_name = node_name
                value_name = node_name
            idx = field_index.get(field_name, len(fields_list))
            return (
                idx,
                0,
                _sankey_value_sort_key(field_name, value_name),
                -node_counts[node_name],
                node_name,
            )

        nodes = [{"name": name} for name in sorted(node_counts.keys(), key=_node_sort_key)]
        links = [
            {"source": source, "target": target, "value": value}
            for (source, target), value in sorted(
                links_dict.items(),
                key=lambda item: (
                    _node_sort_key(item[0][0]),
                    _node_sort_key(item[0][1]),
                ),
            )
            if value >= 1
        ]

        resp_data = {'nodes': nodes, 'links': links}
        STATS_CACHE[cache_key] = resp_data

        return jsonify(resp_data)
    except Exception as e:
        return jsonify({'error': safe_error_message(e)}), 500
    finally:
        conn.close()
