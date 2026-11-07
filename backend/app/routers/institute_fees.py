"""Institute-admin fee management (HANDOFF gap audit, flow A1).

Before this file NOBODY could create or see fees for an institute: every teacher fee route is
freelancer-only (an institute teacher never touches money) and the institute admin had no fee
routes at all. These routes give the institute admin the same fee tools a freelancer has, scoped
to their own institute, by reusing the handlers in routers/payments.py unchanged - so the rules
(fee ledger, partial payments, receipts, notices, reminder gating by plan) cannot drift apart.

owner_scope()/owner_for_teacher() only read `.institute_id` and `.id` from the actor, so a tiny
stand-in with institute_id set and no teacher id is enough to get institute-wide scoping.
Fee state still changes ONLY through services/fee_ledger.py (the shared handlers call it).
"""
from types import SimpleNamespace
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from ..auth import get_current_institute_admin
from ..database import get_db
from ..models import Institute
from ..schemas import (
    FeeCreate, FeeCreateResult, FeeRecordDetail, ManualPaymentRequest, PayoutStatus, ReceiptOut,
)
from . import payments

router = APIRouter(prefix="/institute/fees", tags=["institute-fees"])


def _actor(institute: Institute) -> SimpleNamespace:
    # institute_id set => owner_scope(...) == "this institute's rows"; no teacher id.
    return SimpleNamespace(institute_id=institute.id, id=None)


@router.get("/records", response_model=List[FeeRecordDetail])
def list_records(paid: Optional[bool] = None, db: Session = Depends(get_db),
                 institute: Institute = Depends(get_current_institute_admin)):
    return payments.list_fee_records(paid=paid, db=db, teacher=_actor(institute))


@router.post("", response_model=FeeCreateResult)
def create_fees(payload: FeeCreate, background_tasks: BackgroundTasks, db: Session = Depends(get_db),
                institute: Institute = Depends(get_current_institute_admin)):
    return payments.create_fees(payload=payload, background_tasks=background_tasks, db=db,
                                teacher=_actor(institute))


@router.post("/{fee_id}/mark-paid", response_model=FeeRecordDetail)
def mark_paid(fee_id: str, background_tasks: BackgroundTasks, payload: Optional[ManualPaymentRequest] = None,
              db: Session = Depends(get_db), institute: Institute = Depends(get_current_institute_admin)):
    return payments.mark_fee_paid_manually(fee_id=fee_id, background_tasks=background_tasks, payload=payload,
                                           db=db, teacher=_actor(institute))


@router.delete("/{fee_id}")
def delete_fee(fee_id: str, db: Session = Depends(get_db),
               institute: Institute = Depends(get_current_institute_admin)):
    return payments.delete_fee(fee_id=fee_id, db=db, teacher=_actor(institute))


@router.get("/receipts/{payment_id}", response_model=ReceiptOut)
def receipt(payment_id: str, db: Session = Depends(get_db),
            institute: Institute = Depends(get_current_institute_admin)):
    return payments.teacher_receipt(payment_id=payment_id, db=db, teacher=_actor(institute))


@router.get("/payout-status", response_model=PayoutStatus)
def payout_status(db: Session = Depends(get_db),
                  institute: Institute = Depends(get_current_institute_admin)):
    return payments.payout_status(db=db, teacher=_actor(institute))


@router.post("/send-reminders-now")
def send_reminders_now(db: Session = Depends(get_db),
                       institute: Institute = Depends(get_current_institute_admin)):
    return payments.trigger_fee_reminders(db=db, teacher=_actor(institute))
