from libs.messenger_common.web import make_app
from .endpoints import router

def create_app(**dependencies):
    return make_app("stories", router, **dependencies)


app = create_app()
