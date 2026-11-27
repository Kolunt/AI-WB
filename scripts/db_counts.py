import sqlite3
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "data/ai_wb.sqlite"
c = sqlite3.connect(path)
c.row_factory = sqlite3.Row
print("schema", c.execute("select version from schema_version").fetchone())
print("anomalies", c.execute("select status, count(*) from anomalies group by status").fetchall())
print("incidents_open", c.execute("select count(*) from incidents where status in ('open','explained')").fetchone()[0])
print("explained_incidents", c.execute("select count(*) from explanations where incident_id is not null").fetchone()[0])
