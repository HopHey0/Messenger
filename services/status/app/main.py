from libs.messenger_common.web import make_app
from .endpoints import router
from .consumer import handle

def create_app(**dependencies):
    return make_app("status", router, handle=handle, **dependencies)


app = create_app()
