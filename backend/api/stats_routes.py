from flask import Blueprint, request, jsonify
from config import VALID_TABLES
from database import get_db

stats_bp = Blueprint('stats', __name__)

@stats_bp.route('/stats/pests', methods=['GET'])
def pest_stats():
    """获取 Pest Order 统计数据"""
    conn = get_db()
    try:
        order_to_species = {}

        for table in VALID_TABLES:
            cursor = conn.execute(f'PRAGMA table_info({table})')
            columns = [row['name'] for row in cursor.fetchall()]

            if 'Pest Order' not in columns or 'Target Pest' not in columns:
                continue

            rows = conn.execute(
                f'SELECT "Pest Order", "Target Pest" FROM {table} '
                f'WHERE "Pest Order" IS NOT NULL AND "Pest Order" != "" '
                f'AND "Target Pest" IS NOT NULL AND "Target Pest" != ""'
            ).fetchall()

            for row in rows:
                orders = [o.strip() for o in str(row[0]).split(',')]
                pests = [p.strip() for p in str(row[1]).split(',')]
                
                for o in orders:
                    if not o: continue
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

        return jsonify({'data': result[:20]})
    finally:
        conn.close()

@stats_bp.route('/stats/radial-tree', methods=['GET'])
def radial_tree_stats():
    """获取 Target Pest 的系统发育树层级数据"""
    conn = get_db()
    try:
        hierarchy = {}
        
        for table in VALID_TABLES:
            cursor = conn.execute(f'PRAGMA table_info({table})')
            columns = [row['name'] for row in cursor.fetchall()]

            if 'Pest Order' not in columns or 'Target Pest' not in columns:
                continue

            rows = conn.execute(
                f'SELECT "Pest Order", "Target Pest" FROM {table} '
                f'WHERE "Pest Order" IS NOT NULL AND "Pest Order" != "" '
                f'AND "Target Pest" IS NOT NULL AND "Target Pest" != ""'
            ).fetchall()

            for row in rows:
                orders = [o.strip() for o in str(row[0]).split(',')]
                pests = [p.strip() for p in str(row[1]).split(',')]
                
                for o in orders:
                    if not o: continue
                    if o not in hierarchy:
                        hierarchy[o] = {}
                        
                    for p in pests:
                        if not p: continue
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
    if len(fields_list) < 2:
        return jsonify({'nodes': [], 'links': []})

    def normalize_gene_type(val):
        if not val: return 'Other'
        s = str(val).lower()
        for char in ['[', ']', "'", '"']: s = s.replace(char, '')
        s = s.strip()
        if not s: return 'Other'
        
        core_exact = [
            'Immunity', 'Stress response', 'Digestion', 'Sex determination', 'Reproduction', 
            'Morphology development', 'Cuticle', 'Circadian', 'Nervous system', 'Sensory system', 
            'Metabolism', 'Metamorphosis', 'Transporter', 'Cellular function', 'Cellular structure', 'RNAi'
        ]
        for c in core_exact:
            if c.lower() in s: return c
                
        if 'immun' in s: return 'Immunity'
        if 'stress' in s: return 'Stress response'
        if 'digest' in s or 'gut' in s: return 'Digestion'
        if 'sex' in s: return 'Sex determination'
        if 'reproduct' in s or 'fecund' in s or 'ovar' in s: return 'Reproduction'
        if 'morpholog' in s or 'develop' in s or 'growth' in s: return 'Morphology development'
        if 'cuticle' in s or 'chitin' in s: return 'Cuticle'
        if 'circadian' in s or 'clock' in s: return 'Circadian'
        if 'nerv' in s or 'synap' in s or 'neuro' in s: return 'Nervous system'
        if 'sensor' in s or 'olfact' in s or 'odor' in s or 'vision' in s: return 'Sensory system'
        if 'metabol' in s or 'biosynthe' in s or 'energy' in s: return 'Metabolism'
        if 'metamorph' in s or 'molt' in s or 'pupa' in s: return 'Metamorphosis'
        if 'transport' in s or 'carrier' in s or 'channel' in s or 'pump' in s: return 'Transporter'
        if 'cell cycle' in s or 'apoptosis' in s or 'autophagy' in s or 'proliferat' in s: return 'Cellular function'
        if 'cytoskeleton' in s or 'actin' in s or 'tubulin' in s or 'membrane' in s: return 'Cellular structure'
        if 'dicer' in s or 'argonaute' in s or 'sirna' in s: return 'RNAi'
        return 'Other'

    conn = get_db()
    try:
        links_dict = {}
        valid_nodes = set()
        
        for table in VALID_TABLES:
            cursor = conn.execute(f'PRAGMA table_info({table})')
            columns = [row['name'] for row in cursor.fetchall()]
            
            db_fields = [f for f in fields_list if f != 'Pesticide Type']
            missing = [f for f in db_fields if f not in columns]
            if missing:
                continue
                
            cols_sql = ", ".join([f'"{f}"' for f in db_fields]) if db_fields else "1"
            rows = conn.execute(f'SELECT {cols_sql} FROM {table}').fetchall()
            
            for row in rows:
                vals = []
                valid = True
                for idx, f in enumerate(fields_list):
                    if f == 'Pesticide Type':
                        val = table.upper()
                    else:
                        val = row[f]
                        
                    if not val or str(val).strip() == "":
                        valid = False
                        break
                    
                    val_str = str(val).strip()
                    if f == "Knockdown Efficiency" or f in ["Target Pest Survival", "RNAi Efficiency on Phenotype"]:
                        val_lower = val_str.lower()
                        if val_lower.startswith('high'):
                            val_str = 'High'
                        elif val_lower.startswith('medium'):
                            val_str = 'Medium'
                        elif val_lower.startswith('low'):
                            val_str = 'Low'
                        else:
                            val_str = 'Other'
                    elif f == "Gene Type":
                        val_str = normalize_gene_type(val_str)
                            
                    vals.append(f"{f}: {val_str}")
                    
                if not valid:
                    continue
                    
                for i in range(len(vals) - 1):
                    source = vals[i]
                    target = vals[i+1]
                    key = (source, target)
                    links_dict[key] = links_dict.get(key, 0) + 1
                    
        raw_links = [{"source": k[0], "target": k[1], "value": v} for k, v in links_dict.items()]
        links = [l for l in raw_links if l['value'] >= 1]
        
        for l in links:
            valid_nodes.add(l['source'])
            valid_nodes.add(l['target'])
            
        nodes = [{"name": n} for n in valid_nodes]
        
        return jsonify({'nodes': nodes, 'links': links})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()
