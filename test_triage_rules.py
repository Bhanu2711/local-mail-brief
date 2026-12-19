import unittest
from triage_rules import apply_obvious_signals


class ObviousTriageSignals(unittest.TestCase):
    def rate(self, subject, body, category="Work", importance=3):
        original=dict(category=category,importance=importance,summary="Model summary stays unchanged.")
        result=apply_obvious_signals(dict(subject=subject,body=body),original)
        self.assertEqual(original["summary"],"Model summary stays unchanged.")
        self.assertEqual(original["importance"],importance)
        return result["category"],result["importance"]

    def test_marketing_word_and_price_not_obligation(self):
        self.assertEqual(self.rate("Clearance sale","Save 70% before noon. No action is required.", "Finance",5),("Other",1))

    def test_paid_receipt_not_urgent_even_if_expensive(self):
        self.assertEqual(self.rate("Payment receipt","We received INR 120,000. Paid in full. Nothing else is required.","Finance",5),("Finance",2))

    def test_pending_financial_request_not_demoted_like_receipt(self):
        body="The payment was reversed and this invoice is due today. Payment is required to avoid service interruption."
        self.assertEqual(self.rate("Payment issue",body,"Finance",2),("Finance",4))

    def test_work_deadline_with_consequence(self):
        self.assertEqual(self.rate("Site notice","Please complete the training by Thursday or access will be suspended."),("Work",4))

    def test_routine_status(self):
        self.assertEqual(self.rate("Building notice","Normal service resumed after maintenance. No action is required."),("Updates",2))

    def test_no_inference_about_missing_text(self):
        self.assertEqual(self.rate("Site notice","Routine project background for the weekly archive."),("Work",3))

    def test_mixed_security_ad_text_does_not_hide_security(self):
        body="Read the notice on an unrecognized card transaction. Examples below include an ad saying no action is required."
        self.assertEqual(self.rate("Flash sale text quoted in notice",body,"Finance",5),("Finance",5))

    def test_ambiguous_text_leaves_model_output_alone(self):
        self.assertEqual(self.rate("Please review","Might need to discuss around Monday.", "Personal",3),("Personal",3))

    def test_explicit_account_action_today(self):
        body="An unauthorized payment is pending. Contact your bank today through your official banking app."
        self.assertEqual(self.rate("Account alert",body,"Other",2),("Finance",4))

    def test_offer_excerpt_preserves_price_instead_of_inventing_free(self):
        body="This is an advertisement for a new phone at INR 89,999. No action required? No action is required."
        model=dict(summary="A free phone",category="Other",importance=1)
        r=apply_obvious_signals(dict(body=body,subject="Optional offer"),model)
        self.assertIn("INR 89,999",r["summary"])
        self.assertNotIn("free",r["summary"])

    def test_unknown_quantity_switches_to_original_excerpt(self):
        model=dict(summary="There are 900 seats.",category="Other",importance=2)
        r=apply_obvious_signals(dict(body="Here are 20 seats.",subject="Seating"),model)
        self.assertEqual(r["summary"],"Email excerpt: Here are 20 seats.")
