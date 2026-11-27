"""
Notification subsystem stub (SMS / WhatsApp integration).
Designed for Pakistani Telco SMS Gateways (e.g. Jazz, Telenor, Zong) and WhatsApp Cloud API.
Provides simulation and logging of outbound fee alerts without calling live APIs.
"""
import logging
from django.utils import timezone

logger = logging.getLogger('notifications')


def send_fee_reminder(student, challan, event_type='UPCOMING_DUE'):
    """
    Stub function to send SMS and/or WhatsApp notification to student and guardian.
    event_type choices:
    - 'NEW_CHALLAN': Sent when challan is issued.
    - 'UPCOMING_DUE': Reminder 3 days before due date.
    - 'OVERDUE': Warning when challan has become overdue.
    - 'PAYMENT_RECEIVED': Confirmation receipt alert.
    """
    recipient_phone = student.guardian_phone or student.phone
    college_name = "Govt. Islamia Graduate College Civil Lines Lahore"

    if event_type == 'NEW_CHALLAN':
        message = (
            f"Dear Parent/Guardian, Fee Challan {challan.challan_no} for {student.name} "
            f"({student.roll_no}) of amount Rs. {challan.total_payable:,.2f} has been issued. "
            f"Due date is {challan.due_date.strftime('%d-%b-%Y')}. "
            f"Please deposit at NBP Civil Lines Branch. - {college_name}"
        )
    elif event_type == 'UPCOMING_DUE':
        message = (
            f"REMINDER: Fee Challan {challan.challan_no} for {student.name} "
            f"({student.roll_no}) of Rs. {challan.balance_due:,.2f} is due on "
            f"{challan.due_date.strftime('%d-%b-%Y')}. Please deposit on time to avoid late fines. - {college_name}"
        )
    elif event_type == 'OVERDUE':
        message = (
            f"URGENT: Fee Challan {challan.challan_no} for {student.name} "
            f"({student.roll_no}) is OVERDUE. Outstanding balance: Rs. {challan.balance_due:,.2f}. "
            f"Late fine of Rs. {challan.fine_amount:,.2f} has been applied. - {college_name}"
        )
    elif event_type == 'PAYMENT_RECEIVED':
        message = (
            f"CONFIRMATION: Payment received for {student.name} ({student.roll_no}). "
            f"Challan: {challan.challan_no}. Remaining balance: Rs. {challan.balance_due:,.2f}. - {college_name}"
        )
    else:
        message = f"Fee notification for {student.roll_no}: Challan {challan.challan_no}. - {college_name}"

    payload = {
        'timestamp': timezone.now().isoformat(),
        'recipient_phone': recipient_phone,
        'student_roll': student.roll_no,
        'challan_no': challan.challan_no,
        'event_type': event_type,
        'message_text': message,
        'status': 'SIMULATED_SUCCESS',
        'provider': 'MOCK_TELCO_GATEWAY_PAKISTAN',
    }

    logger.info(f"[FEE-NOTIFICATION-STUB] Dispatched alert to {recipient_phone}: {message}")
    return payload
