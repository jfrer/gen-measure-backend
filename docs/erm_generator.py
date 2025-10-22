from pathlib import Path
from eralchemy import render_er

basedir = Path(__file__).parent.absolute()

render_er(f"sqlite:///{basedir}/../app/database.db", f"{basedir}/erm.pdf")
render_er(f"sqlite:///{basedir}/../app/database.db", f"{basedir}/erm.png")