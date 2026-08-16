from lecturepipe.acquisition.cookie_helper import is_panopto_url


def test_is_panopto_url_true_for_panopto_domain():
    assert is_panopto_url("https://myschool.hosted.panopto.com/Panopto/Pages/Viewer.aspx?id=1")


def test_is_panopto_url_false_for_other_domain():
    assert not is_panopto_url("https://myschool.edu/login")
