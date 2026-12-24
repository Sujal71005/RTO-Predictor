import pytest
from pydantic import ValidationError

from app.schemas.intervention import InterventionResponseUpdateRequest


@pytest.mark.parametrize("value", [
    "awaiting_response",
    "confirmed",
    "declined_confirmation",
    "prepaid_interest",
    "cancelled_by_customer",
    "converted_to_prepaid",
    "no_response",
    "not_applicable",
])
def test_all_supported_customer_response_values_are_accepted(value):
    assert InterventionResponseUpdateRequest(customer_response=value).customer_response == value


def test_customer_response_is_still_normalized_and_unknown_values_rejected():
    assert InterventionResponseUpdateRequest(customer_response=" CONFIRMED ").customer_response == "confirmed"
    with pytest.raises(ValidationError):
        InterventionResponseUpdateRequest(customer_response="unsupported_response")
