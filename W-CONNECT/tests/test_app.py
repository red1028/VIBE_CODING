import os,tempfile
from pathlib import Path
root=tempfile.TemporaryDirectory();os.environ.update(DATA_DIR=root.name,DATABASE_URL='sqlite:///'+str(Path(root.name)/'test.db'),DEMO_PASSWORD='test-only-password',ALLOW_ORGANIZATION_SHARE='true',APP_MODE='development')
from fastapi.testclient import TestClient
from app.main import app
from PIL import Image
import io
H={'X-WC-Request':'1'}
def test_flow():
 with TestClient(app,headers=H) as c:
  def login(n): assert c.post('/api/login',json={'username':n,'password':'test-only-password'}).status_code==200
  login('demo'); b={'info':{'name':'Test Person','mobile':'01012345678','company':'Test Co'},'memo':'private note'}
  image=io.BytesIO();Image.new('RGB',(100,60),'white').save(image,format='PNG');r=c.post('/api/images',files={'file':('test.png',image.getvalue(),'image/png')});assert r.status_code==200; im=r.json()['id'];b['image_id']=im
  assert c.post('/api/images/'+im+'/ocr').status_code==503
  r=c.post('/api/cards',json=b);assert r.status_code==200;id=r.json()['id']
  assert c.post('/api/duplicates',json=b).json()[0]['id']==id
  login('demo2');assert c.get('/api/cards/'+id).status_code==404;assert c.get('/api/images/'+im).status_code==404;assert c.post('/api/duplicates',json=b).json()==[]
  login('demo');b.update(visibility='DEPARTMENT',share_reason='test business purpose',expected_version=1);assert c.put('/api/cards/'+id,json=b).status_code==200;assert c.put('/api/cards/'+id,json=b).status_code==409
  assert len(c.get('/api/cards/'+id+'/history').json())==2;assert c.post('/api/cards/'+id+'/interactions',json={'note':'test meeting'}).status_code==200
  login('demo2');r=c.get('/api/cards/'+id);assert r.status_code==200;assert 'mobile' not in r.json()['info'];assert not r.json()['memo'];assert c.get('/api/cards?q=01012345678').json()==[];assert c.put('/api/cards/'+id,json=b).status_code==404;assert c.get('/api/cards/'+id+'/history').status_code==404
  login('demo3');assert c.get('/api/cards/'+id).status_code==404
  login('demo');b.update(visibility='PRIVATE',expected_version=2);assert c.put('/api/cards/'+id,json=b).status_code==200;assert c.delete('/api/cards/'+id).status_code==200;assert c.get('/api/cards/'+id).status_code==404
