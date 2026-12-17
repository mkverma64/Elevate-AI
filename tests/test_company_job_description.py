import unittest
from unittest.mock import patch

from services.ai_service import analyze_general_company, analyze_job_description


class AnalyzeJobDescriptionTests(unittest.TestCase):
    def test_general_company_guide_is_not_company_requirements(self):
        response = {
            "summary": "General software engineering preparation advice.",
            "practice_topic": "Data structures and backend fundamentals",
            "role_requirements": ["Review API design"],
            "eligibility_requirements": [],
            "technical_skills": ["Python"],
            "preferred_skills": ["SQL"],
            "experience_requirements": [],
            "location_and_work_arrangement": [],
            "assessment_stages": [],
            "application_steps": [],
            "programming_languages": ["Python", "Java"],
            "aptitude_topics": ["Logical reasoning"],
            "interview_topics": ["Data structures"],
        }
        with patch("services.ai_service.ask", return_value=response):
            result = analyze_general_company("Adobe", "Software Engineer")

        self.assertEqual(result["criteria_scope"], "general preparation suggestions")
        self.assertFalse(result["criteria_found"])
        self.assertEqual(result["official_criteria"], [])
        self.assertEqual(result["technical_skills"], ["Python"])

    def test_extracts_requirements_and_preparation_topics(self):
        response = {
            "summary": "A software engineering role.",
            "required_skills": ["Python"],
            "qualifications": ["Bachelor's degree"],
            "responsibilities": ["Build services"],
            "interview_topics": ["Data structures"],
            "keywords": ["Python", "APIs"],
            "profile_summary": "No profile was provided.",
            "matching_requirements": [],
            "requirements_to_explore": [],
        }
        with patch("services.ai_service.ask", return_value=response):
            result = analyze_job_description(
                "Example company",
                "Software engineer",
                "A sufficiently long job description " * 5,
            )

        self.assertEqual(result["required_skills"], ["Python"])
        self.assertEqual(result["interview_topics"], ["Data structures"])
        self.assertIn("No profile", result["profile_summary"])

    def test_rejects_short_descriptions_without_calling_ai(self):
        with patch("services.ai_service.ask") as ask:
            with self.assertRaises(ValueError):
                analyze_job_description("Example company", "Software engineer", "Too short")
        ask.assert_not_called()

    def test_rejects_malformed_ai_output(self):
        with patch("services.ai_service.ask", return_value={"summary": "Incomplete"}):
            with self.assertRaises(ValueError):
                analyze_job_description(
                    "Example company",
                    "Software engineer",
                    "A sufficiently long job description " * 5,
                )

    def test_includes_profile_comparison_without_claiming_unstated_gaps(self):
        response = {
            "summary": "A software engineering role.",
            "required_skills": ["Python"],
            "qualifications": [],
            "responsibilities": ["Build services"],
            "interview_topics": ["APIs"],
            "keywords": ["Python"],
            "profile_summary": "Python experience appears in the supplied profile.",
            "matching_requirements": ["Python experience"],
            "requirements_to_explore": ["Cloud deployment experience was not mentioned."],
        }
        with patch("services.ai_service.ask", return_value=response) as ask:
            result = analyze_job_description(
                "Example company",
                "Software engineer",
                "A sufficiently long job description " * 5,
                "I have used Python to build small web applications.",
            )

        self.assertIn("Python experience", result["matching_requirements"])
        self.assertIn("candidate_profile", ask.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
