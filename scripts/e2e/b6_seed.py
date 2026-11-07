"""B6 seed: institute (phone alerts OFF) with one batch, one teacher, a student whose parent HAS a login and one whose
parent has NOT; a freelancer with a student; a platform admin. DB: /tmp/e2e6.db. See README.md."""
import os, sys
os.environ["DATABASE_URL"] = "sqlite:////tmp/e2e6.db"; os.environ["JWT_SECRET"] = "e2e-secret"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "backend"))
from app.database import SessionLocal, engine, Base
from app import models as m
from app.auth import hash_password
from app.services import subscriptions as subs

Base.metadata.create_all(bind=engine)
db = SessionLocal()
i = m.Institute(name="Bright Minds", owner_phone="9500000001", hashed_password=hash_password("pw1234")); db.add(i); db.commit()
subs.start_trial(db, subs.owner_for_institute(i)); db.commit()
a = m.Batch(institute_id=i.id, name="Batch Alpha"); db.add(a); db.commit()
ta = m.Teacher(institute_id=i.id, name="Meera Iyer", phone="9100000005", hashed_password=hash_password("pw1234")); db.add(ta); db.commit()
db.add(m.TeacherBatchAssignment(teacher_id=ta.id, batch_id=a.id)); db.commit()
def stu(name, phone, parent):
    s = m.Student(institute_id=i.id, name=name, phone=phone, parent_phone="93" + phone[2:], batch_id=a.id,
                  hashed_password=hash_password("1234"), parent_pin_hash=hash_password("4321") if parent else None)
    db.add(s); db.commit()
stu("Chitra Sen", "9200000051", True); stu("Farah Khan", "9200000053", False)
f = m.Teacher(institute_id=None, name="Kiran Rao", phone="9100000009", hashed_password=hash_password("pw1234")); db.add(f); db.commit()
subs.start_trial(db, subs.owner_for_teacher(f)); db.commit()
db.add(m.Student(institute_id=None, teacher_id=f.id, name="Solo Student", phone="9200000099", parent_phone="9300000099", hashed_password=hash_password("1234")))
db.add(m.PlatformAdmin(phone="9000000001", hashed_password=hash_password("pw1234"))); db.commit()
print("seeded")
