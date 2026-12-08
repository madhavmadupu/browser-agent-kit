from browser_agent_kit.tasks import SUPPORTED_ACTIONS


def test_new_actions_registered():
    assert {"download", "check_signed_in", "detect_blocker", "guard"} <= SUPPORTED_ACTIONS
