import os, sys
os.environ["DATABASE_URL"]="sqlite:////tmp/e2e2.db"; os.environ["JWT_SECRET"]="e2e-secret"
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","backend"))
from datetime import datetime, timedelta
from app.database import SessionLocal, engine, Base
from app import models as m
from app.auth import hash_password
from app.services import subscriptions as subs
Base.metadata.create_all(bind=engine)
db=SessionLocal()
i=m.Institute(name="Bright Minds",owner_phone="9400000001",hashed_password=hash_password("pw1234")); db.add(i); db.commit()
subs.start_trial(db, subs.owner_for_institute(i)); db.commit()
a=m.Batch(institute_id=i.id,name="Batch Alpha"); db.add(a); db.commit()
t=m.Teacher(institute_id=i.id,name="Meera Iyer",phone="9100000002",hashed_password=hash_password("pw1234")); db.add(t); db.commit()
db.add(m.TeacherBatchAssignment(teacher_id=t.id,batch_id=a.id))
s=m.Student(institute_id=i.id,name="Chitra Sen",phone="9200000010",parent_phone="9300000010",batch_id=a.id,hashed_password=hash_password("1234"),parent_pin_hash=hash_password("4321")); db.add(s); db.commit()
now=datetime.utcnow()
for subj,d in (("Mathematics",1),("Physics",2)):
    db.add(m.ClassSession(institute_id=i.id,teacher_id=t.id,batch_id=a.id,subject=subj,start_time=now+timedelta(days=d),end_time=now+timedelta(days=d,hours=1)))
db.commit(); print("seeded")
