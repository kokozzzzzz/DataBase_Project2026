from pathlib import Path
import json
import argparse
import os
import sys
sys.stdout.reconfigure(encoding='utf-8')
repo=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(repo))
from dotenv import load_dotenv
from app.database.connection import database_connection
parser=argparse.ArgumentParser(description='只读导出数据库元数据，不导出业务明细')
parser.add_argument('--output',type=Path,default=repo/'docs/design/2026-12-01-global-design/schema_snapshot.json')
args=parser.parse_args()
load_dotenv(repo/'.env')
with database_connection() as conn:
    with conn.cursor() as c:
        data={}
        queries={
          'environment':'SELECT VERSION() AS version,@@session.time_zone AS zone',
          'tables':"SELECT TABLE_NAME,TABLE_COMMENT,ENGINE,TABLE_COLLATION FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME",
          'columns':"SELECT TABLE_NAME,ORDINAL_POSITION,COLUMN_NAME,COLUMN_TYPE,IS_NULLABLE,COLUMN_DEFAULT,COLUMN_KEY,EXTRA,COLUMN_COMMENT,CHARACTER_MAXIMUM_LENGTH,NUMERIC_PRECISION,NUMERIC_SCALE,DATETIME_PRECISION FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_NAME,ORDINAL_POSITION",
          'keys':"SELECT k.TABLE_NAME,k.CONSTRAINT_NAME,t.CONSTRAINT_TYPE,k.COLUMN_NAME,k.ORDINAL_POSITION,k.REFERENCED_TABLE_NAME,k.REFERENCED_COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE k JOIN information_schema.TABLE_CONSTRAINTS t ON t.CONSTRAINT_SCHEMA=k.CONSTRAINT_SCHEMA AND t.TABLE_NAME=k.TABLE_NAME AND t.CONSTRAINT_NAME=k.CONSTRAINT_NAME WHERE k.TABLE_SCHEMA=DATABASE() ORDER BY k.TABLE_NAME,k.CONSTRAINT_NAME,k.ORDINAL_POSITION",
          'indexes':"SELECT TABLE_NAME,INDEX_NAME,NON_UNIQUE,SEQ_IN_INDEX,COLUMN_NAME,INDEX_TYPE,EXPRESSION FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_NAME,INDEX_NAME,SEQ_IN_INDEX",
          'checks':"SELECT t.TABLE_NAME,c.CONSTRAINT_NAME,c.CHECK_CLAUSE FROM information_schema.CHECK_CONSTRAINTS c JOIN information_schema.TABLE_CONSTRAINTS t ON t.CONSTRAINT_SCHEMA=c.CONSTRAINT_SCHEMA AND t.CONSTRAINT_NAME=c.CONSTRAINT_NAME WHERE c.CONSTRAINT_SCHEMA=DATABASE() ORDER BY t.TABLE_NAME,c.CONSTRAINT_NAME",
        }
        for name,query in queries.items():
            c.execute(query);data[name]=c.fetchall()
        names={r['TABLE_NAME'] for r in data['tables']}
        data['view_columns']=[r for r in data['columns'] if r['TABLE_NAME'] not in names]
        data['columns']=[r for r in data['columns'] if r['TABLE_NAME'] in names]
        counts={}
        for table in data['tables']:
            name=table['TABLE_NAME'];assert name.replace('_','').isalnum();c.execute('SELECT COUNT(*) AS n FROM `'+name+'`');counts[name]=c.fetchone()['n']
        data['counts']=counts
args.output.parent.mkdir(parents=True,exist_ok=True)
args.output.write_text(json.dumps(data,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
print('Read actual schema:',len(data['tables']),'tables,',len(data['columns']),'columns.')
