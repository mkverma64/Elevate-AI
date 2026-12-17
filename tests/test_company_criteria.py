import unittest
from unittest.mock import Mock, patch

from services.company_criteria import (
    _read_official_page,
    check_official_criteria,
    validate_official_job_url,
)


def valid_criteria_response():
    return {
        "summary": "The general early-career page does not specify this role's criteria.",
        "criteria_found": False,
        "role_requirements": [],
        "eligibility_requirements": [],
        "technical_skills": [],
        "experience_requirements": [],
        "location_and_work_arrangement": [],
        "assessment_stages": [],
        "application_steps": [],
        "related_program_information": [
            "Wipro describes an early-career program."
        ],
        "practice_topic": "Technical graduate interview preparation",
        "practice_topic_basis": (
            "General preparation suggestion only; the page does not list role criteria"
        ),
    }


class CheckOfficialCriteriaTests(unittest.TestCase):
    def test_related_program_details_do_not_become_role_criteria(self):
        response = valid_criteria_response()
        with patch(
            "services.company_criteria._read_official_page",
            return_value=("https://careers.wipro.com/content/Early-Careers/", "page text", False),
        ), patch("services.company_criteria.ask", return_value=response):
            result = check_official_criteria("Wipro", "Project Engineer")

        self.assertFalse(result["criteria_found"])
        self.assertEqual(result["criteria_scope"], "general careers page")
        self.assertEqual(result["official_criteria"], [])
        self.assertEqual(
            result["related_program_information"],
            ["Wipro describes an early-career program."],
        )

    def test_exact_posting_extracts_separate_hiring_criteria(self):
        response = valid_criteria_response()
        response.update({
            "summary": "This specific posting lists a degree and Python experience.",
            "criteria_found": True,
            "role_requirements": ["Build backend services with Python"],
            "eligibility_requirements": ["Bachelor's degree or equivalent experience"],
            "technical_skills": ["Python"],
            "experience_requirements": ["Experience with REST APIs"],
            "location_and_work_arrangement": ["Seattle, hybrid"],
            "assessment_stages": ["Technical interview"],
            "application_steps": ["Submit a resume online"],
            "related_program_information": [],
        })
        posting_url = "https://careers.wipro.com/jobs/123"
        with patch(
            "services.company_criteria._read_official_page",
            return_value=(posting_url, "official posting text", True),
        ), patch("services.company_criteria.ask", return_value=response) as ask:
            result = check_official_criteria("Wipro", "Project Engineer", posting_url)

        self.assertEqual(result["criteria_scope"], "specific job posting")
        self.assertTrue(result["job_details_available"])
        self.assertEqual(result["eligibility_requirements"], ["Bachelor's degree or equivalent experience"])
        self.assertEqual(result["technical_skills"], ["Python"])
        self.assertIn('"source_scope": "specific job posting"', ask.call_args.args[0])

    def test_rejects_job_posting_url_outside_company_domain(self):
        with self.assertRaises(ValueError):
            validate_official_job_url("Amazon", "https://careers-amazon.example/jobs/123")

    def test_rejects_credentials_and_non_https_posting_urls(self):
        with self.assertRaises(ValueError):
            validate_official_job_url("Amazon", "http://www.amazon.jobs/jobs/123")
        with self.assertRaises(ValueError):
            validate_official_job_url("Amazon", "https://user:password@www.amazon.jobs/jobs/123")

    def test_does_not_follow_redirect_to_untrusted_domain(self):
        response = Mock()
        response.is_redirect = True
        response.is_permanent_redirect = False
        response.headers = {"Location": "https://attacker.example/job"}
        response.close = Mock()
        with patch("services.company_criteria.requests.get", return_value=response) as get:
            with self.assertRaises(ValueError):
                _read_official_page("Amazon", "https://www.amazon.jobs/jobs/123")

        get.assert_called_once()
        response.close.assert_called_once()

    def test_reads_html_only_from_configured_official_domain(self):
        response = Mock()
        response.is_redirect = False
        response.is_permanent_redirect = False
        response.url = "https://careers.wipro.com/jobs/123"
        response.headers = {"Content-Type": "text/html; charset=utf-8"}
        response.text = "<html><body>" + ("Official early-career job requirements. " * 8) + "</body></html>"
        response.raise_for_status = Mock()
        with patch("services.company_criteria.requests.get", return_value=response) as get:
            page_url, page_text, has_job_details = _read_official_page(
                "Wipro",
                " https://careers.wipro.com/jobs/123 ",
            )

        self.assertEqual(page_url, "https://careers.wipro.com/jobs/123")
        self.assertIn("Official early-career job requirements.", page_text)
        self.assertFalse(has_job_details)
        self.assertFalse(get.call_args.kwargs["allow_redirects"])

    def test_extracts_javascript_embedded_job_details(self):
        response = Mock()
        response.is_redirect = False
        response.is_permanent_redirect = False
        response.url = "https://careers.adobe.com/us/en/job/software-engineer/R123"
        response.headers = {"Content-Type": "text/html"}
        response.text = (
            "<html><body>Adobe careers</body><script>"
            "var phApp = {}; phApp.ddo = "
            "{\"jobDetail\":{\"data\":{\"job\":{\"title\":\"Software Engineer\","
            "\"jobId\":\"R123\",\"description\":\"Requires a degree and Python experience.\"}}}};"
            "</script></html>"
        )
        response.raise_for_status = Mock()
        with patch("services.company_criteria.requests.get", return_value=response):
            page_url, page_text, has_job_details = _read_official_page(
                "Adobe",
                "https://careers.adobe.com/us/en/job/software-engineer/R123",
            )

        self.assertEqual(page_url, response.url)
        self.assertTrue(has_job_details)
        self.assertIn("Requires a degree and Python experience", page_text)

    def test_extracts_job_posting_json_ld(self):
        response = Mock()
        response.is_redirect = False
        response.is_permanent_redirect = False
        response.url = "https://careers.adobe.com/us/en/job/software-engineer/R123"
        response.headers = {"Content-Type": "text/html"}
        response.text = (
            "<html><body>Adobe careers</body><script type=\"application/ld+json\">"
            "{\"@type\":\"JobPosting\",\"title\":\"Software Engineer\","
            "\"description\":\"Requires a degree and Python experience.\"}"
            "</script></html>"
        )
        response.raise_for_status = Mock()
        with patch("services.company_criteria.requests.get", return_value=response):
            _, page_text, has_job_details = _read_official_page(
                "Adobe",
                "https://careers.adobe.com/us/en/job/software-engineer/R123",
            )

        self.assertTrue(has_job_details)
        self.assertIn("Requires a degree and Python experience", page_text)

    def test_selects_matching_posting_from_embedded_career_search_results(self):
        response = Mock()
        response.is_redirect = False
        response.is_permanent_redirect = False
        response.url = "https://careers.adobe.com/us/en/job/software-engineer/ADOBUSR123EXTERNALENUS"
        response.headers = {"Content-Type": "text/html"}
        response.text = (
            "<html><body>Adobe careers</body><script>"
            "var phApp = {}; phApp.ddo = "
            "{\"eagerLoadRefineSearch\":{\"data\":{\"jobs\":["
            "{\"title\":\"Other job\",\"jobSeqNo\":\"ADOBUSR999EXTERNALENUS\","
            "\"descriptionTeaser_ats\":\"Other job details\"},"
            "{\"title\":\"Software Engineer\",\"jobSeqNo\":\"ADOBUSR123EXTERNALENUS\","
            "\"descriptionTeaser_ats\":\"Requires a degree and Python experience.\"}"
            "]}}};"
            "</script></html>"
        )
        response.raise_for_status = Mock()
        with patch("services.company_criteria.requests.get", return_value=response):
            _, page_text, has_job_details = _read_official_page("Adobe", response.url)

        self.assertTrue(has_job_details)
        self.assertIn("Requires a degree and Python experience", page_text)
        self.assertNotIn("Other job details", page_text)


if __name__ == "__main__":
    unittest.main()
