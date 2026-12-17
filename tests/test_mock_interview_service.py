import unittest
from unittest.mock import patch

from services.ai_service import evaluate_interview, generate_interview_questions


class MockInterviewServiceTests(unittest.TestCase):
    def test_generates_exactly_three_valid_questions(self):
        response = {
            "questions": [
                {"question": "Question {}".format(index), "focus": "communication"}
                for index in range(3)
            ]
        }
        with patch("services.ai_service.ask", return_value=response):
            questions = generate_interview_questions("software engineering", "Intermediate")

        self.assertEqual(len(questions), 3)
        self.assertEqual(questions[0]["question"], "Question 0")

    def test_rejects_malformed_question_response(self):
        with patch("services.ai_service.ask", return_value={"questions": []}):
            with self.assertRaises(ValueError):
                generate_interview_questions("software engineering", "Intermediate")

    def test_orders_scores_by_question_index(self):
        response = {
            "overall_feedback": "Clear answers.",
            "strengths": ["Good reasoning"],
            "improvements": ["Add examples"],
            "scores": [
                {"question_index": index, "score": 70 + index, "feedback": "Useful response"}
                for index in (2, 0, 1)
            ],
        }
        questions = [
            {"question": "Question {}".format(index), "focus": "communication"}
            for index in range(3)
        ]
        with patch("services.ai_service.ask", return_value=response):
            result = evaluate_interview(questions, ["A", "B", "C"])

        self.assertEqual([item["score"] for item in result["scores"]], [70, 71, 72])

    def test_rejects_duplicate_score_indices(self):
        response = {
            "overall_feedback": "Clear answers.",
            "strengths": [],
            "improvements": [],
            "scores": [
                {"question_index": 0, "score": 70, "feedback": "Useful response"},
                {"question_index": 0, "score": 70, "feedback": "Useful response"},
                {"question_index": 2, "score": 70, "feedback": "Useful response"},
            ],
        }
        questions = [
            {"question": "Question {}".format(index), "focus": "communication"}
            for index in range(3)
        ]
        with patch("services.ai_service.ask", return_value=response):
            with self.assertRaises(ValueError):
                evaluate_interview(questions, ["A", "B", "C"])


if __name__ == "__main__":
    unittest.main()
