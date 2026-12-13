from app.services.agent_responses import parse_agent_decision
from app.services.feedback_learning import learned_categories

def test_agent_reply_requires_valid_explicit_json():
    assert parse_agent_decision('{"engage":true,"comment":"Could we discuss a payment partnership?"}') == (True,"Could we discuss a payment partnership?")
    assert parse_agent_decision("I would like to reply to this.") == (False,None)
    assert parse_agent_decision('{"engage":false,"comment":""}') == (False,None)

def test_one_ignored_notification_does_not_change_interests():
    assert learned_categories("payments", "", [("ignored","Promotion")]) == ""

def test_repeated_positive_feedback_adds_a_dynamic_category():
    rows=[("relevant","Promotion"),("commented","Promotion"),("relevant","Promotion")]
    assert learned_categories("payments", "", rows) == "Promotion"

def test_original_manifesto_is_preserved_and_repeated_negative_can_remove_dynamic_category():
    rows=[("ignored","Promotion"),("irrelevant","Promotion"),("ignored","Promotion")]
    assert learned_categories("payments; promotions", "Promotion", rows) == ""
