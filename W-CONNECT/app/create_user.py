import argparse,getpass
from app.main import Base,engine,DB,add_user
p=argparse.ArgumentParser();p.add_argument('username');p.add_argument('department');a=p.parse_args();password=getpass.getpass('Password: ')
if len(password)<12: raise SystemExit('Minimum 12 characters')
Base.metadata.create_all(engine)
with DB() as db: add_user(db,a.username,password,a.department)
