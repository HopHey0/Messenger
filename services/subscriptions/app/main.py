from libs.messenger_common.web import make_app
from .endpoints import router

def create_app(**dependencies):
    return make_app("subscriptions", router, **dependencies)


app = create_app()
