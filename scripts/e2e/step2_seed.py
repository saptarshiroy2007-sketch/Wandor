import os, sys
os.environ["DATABASE_URL"]="sqlite:////tmp/e2e.db"; os.environ["JWT_SECRET"]="e2e-secret"
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","backend"))
from datetime import datetime, timedelta
from app.database import SessionLocal, engine, Base
from app import models as m
from app.auth import hash_password
from app.services import subscriptions as subs
Base.metadata.create_all(bind=engine)
db=SessionLocal()
# freelancer
f=m.Teacher(name="Free Lancer",phone="9100000001",hashed_password=hash_password("pw1234")); db.add(f); db.commit()
subs.start_trial(db, subs.owner_for_teacher(f)); db.commit()
b1=m.Batch(teacher_id=f.id,name="Class 9"); b2=m.Batch(teacher_id=f.id,name="Class 10"); b3=m.Batch(teacher_id=f.id,name="Has Classes"); db.add_all([b1,b2,b3]); db.commit()
s1=m.Student(teacher_id=f.id,name="Asha Roy",phone="9200000001",parent_phone="9300000001",batch_id=b1.id,hashed_password=hash_password("1234"))
s2=m.Student(teacher_id=f.id,name="Bikram Das",phone="9200000002",batch_id=b2.id,hashed_password=hash_password("1234")); db.add_all([s1,s2]); db.commit()
db.add(m.ClassSession(teacher_id=f.id,batch_id=b3.id,subject="Maths",start_time=datetime.utcnow()+timedelta(days=1),end_time=datetime.utcnow()+timedelta(days=1,hours=1)))
def mk_test(title, attempts):
    t=m.Test(teacher_id=f.id,title=title,test_type=m.TestType.mcq_auto,duration_minutes=20,batch_id=b1.id); db.add(t); db.commit()
    db.add(m.Question(test_id=t.id,text="2+2?",option_a="3",option_b="4",option_c="5",option_d="6",correct_option="b")); db.commit()
    for st in attempts: db.add(m.TestAttempt(test_id=t.id,student_id=st.id,submitted_at=datetime.utcnow(),score=1,max_score=1))
    db.commit()
mk_test("Unit Test (no attempts)",[]); mk_test("Chapter Test (attempted)",[s1,s2])
# institute
i=m.Institute(name="Bright Minds",owner_phone="9400000001",hashed_password=hash_password("pw1234")); db.add(i); db.commit()
subs.start_trial(db, subs.owner_for_institute(i)); db.commit()
ia=m.Batch(institute_id=i.id,name="Batch Alpha"); ib=m.Batch(institute_id=i.id,name="Batch Beta"); db.add_all([ia,ib]); db.commit()
it=m.Teacher(institute_id=i.id,name="Inst Teacher",phone="9100000002",hashed_password=hash_password("pw1234")); db.add(it); db.commit()
db.add(m.TeacherBatchAssignment(teacher_id=it.id,batch_id=ia.id))
db.add(m.Student(institute_id=i.id,name="Chitra Sen",phone="9200000010",batch_id=ia.id,hashed_password=hash_password("1234"))); db.commit()
print("seeded")
