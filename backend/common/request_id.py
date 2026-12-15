from uuid import uuid4


def request_id_middleware(get_response):
    def middleware(request):
        request.trace_id = uuid4().hex
        response = get_response(request)
        response["X-Request-ID"] = request.trace_id
        return response

    return middleware
