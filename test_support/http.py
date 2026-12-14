
from libs.messenger_common.models import Error


def check(response, status, model=None):
    assert response.status_code == status, response.text
    if model is not None:
        data = response.json()
        from pydantic import TypeAdapter
        TypeAdapter(model).validate_python(data)
        return data
    return response


def error(response, status):
    return check(response, status, Error)


def unauthenticated(client, cases):
    for method, path, kwargs in cases:
        error(client.request(method, path, **kwargs), 401)
