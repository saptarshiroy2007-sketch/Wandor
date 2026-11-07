"""G78 seed (audit items 7 and 8; same world as b5): an institute with 2 batches, 2 teachers, students, classes (done+marked, upcoming, cancelled) and tests
(one never attempted, one attempted). DB: /tmp/e2e78.db. See README.md."""
import os, sys
os.environ["DATABASE_URL"] = "sqlite:////tmp/e2e78.db"; os.environ["JWT_SECRET"] = "e2e-secret"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "backend"))
from datetime import datetime, timedelta
from app.database import SessionLocal, engine, Base
from app import models as m
from app.auth import hash_password
from app.services import subscriptions as subs

Base.metadata.create_all(bind=engine)
db = SessionLocal()
i = m.Institute(name="Bright Minds", owner_phone="9500000001", hashed_password=hash_password("pw1234")); db.add(i); db.commit()
subs.start_trial(db, subs.owner_for_institute(i)); db.commit()
a = m.Batch(institute_id=i.id, name="Batch Alpha"); b = m.Batch(institute_id=i.id, name="Batch Beta"); db.add_all([a, b]); db.commit()
ta = m.Teacher(institute_id=i.id, name="Meera Iyer", phone="9100000005", hashed_password=hash_password("pw1234"))
tb = m.Teacher(institute_id=i.id, name="Rohan Das", phone="9100000006", hashed_password=hash_password("pw1234")); db.add_all([ta, tb]); db.commit()
db.add_all([m.TeacherBatchAssignment(teacher_id=ta.id, batch_id=a.id), m.TeacherBatchAssignment(teacher_id=tb.id, batch_id=b.id)])
def stu(name, phone, batch, parent=True):
    s = m.Student(institute_id=i.id, name=name, phone=phone, parent_phone="93" + phone[2:], batch_id=batch.id,
                  hashed_password=hash_password("1234"), parent_pin_hash=hash_password("4321") if parent else None)
    db.add(s); db.commit(); return s
chitra = stu("Chitra Sen", "9200000051", a); arun = stu("Arun Pal", "9200000052", a); farah = stu("Farah Khan", "9200000053", a, parent=False)
bimal = stu("Bimal Roy", "9200000054", b)
now = datetime.utcnow()
def cls(subject, batch, teacher, start_h, length=1, status=m.ClassStatus.scheduled):
    c = m.ClassSession(institute_id=i.id, teacher_id=teacher.id, batch_id=batch.id, subject=subject, status=status,
                       start_time=now + timedelta(hours=start_h), end_time=now + timedelta(hours=start_h + length)); db.add(c); db.commit(); return c
done = cls("Physics", a, ta, -30)
db.add_all([m.AttendanceRecord(institute_id=i.id, class_session_id=done.id, student_id=chitra.id, present=True),
            m.AttendanceRecord(institute_id=i.id, class_session_id=done.id, student_id=arun.id, present=True, late=True),
            m.AttendanceRecord(institute_id=i.id, class_session_id=done.id, student_id=farah.id, present=False)])
cls("Mathematics", a, ta, 26); cls("Chemistry", b, tb, 50); cls("Biology", b, tb, 74, status=m.ClassStatus.cancelled)
db.commit()
def test(title, batch, teacher, attempts):
    t = m.Test(institute_id=i.id, teacher_id=teacher.id, title=title, test_type=m.TestType.mcq_auto, duration_minutes=20, batch_id=batch.id)
    db.add(t); db.commit()
    for q in range(3): db.add(m.Question(test_id=t.id, text=f"Q{q}", option_a="1", option_b="2", option_c="3", option_d="4", correct_option="a"))
    for s in attempts: db.add(m.TestAttempt(test_id=t.id, student_id=s.id, submitted_at=now, score=2, max_score=3))
    db.commit()
test("Unit 1 Mechanics", a, ta, [chitra, arun]); test("Weekly quiz", b, tb, [])
print("seeded")
