"""Enrollment-only private route. No change to either default profile."""
from candidate import render_enrollment

ROOT = "/owner/first-pair"


def render():
    files = render_enrollment()
    path = "gateway/nginx.conf"
    files[path] = overlay(files[path].encode("ascii")).decode("ascii")
    return files


def overlay(source):
    """Extend only the pinned enrollment profile. Keep existing routes and cookie filters."""
    text = source.decode("ascii")
    if "enrollment/" not in text or "reporting/" in text or ROOT in text:
        raise ValueError("needs unmodified enrollment gateway")

    def insert(marker, block):
        nonlocal text
        if text.count(marker) != 1:
            raise ValueError("gateway drift")
        text = text.replace(marker, block + marker)

    insert("        ~^GET:/owner/center$ center;", r"""        ~^GET:/owner/first-pair$ center;
        ~^GET:/owner/first-pair/assets/(?:brand\.png|geist\.woff2|styles\.css|(?:react|dom|icons|center)\.js)$ asset;
        ~^POST:/owner/first-pair/(?:begin|finish|cancel)$ api;
""")
    insert("    map $http_cookie $owner_session", """    map $http_cookie $pair_cookie {
        default "";
        "~^__Host-pair=[a-f0-9]{64}$" $http_cookie;
    }
""")
    insert("        location = /owner/center {", """        # The method and original URI allowlist above applies before proxying.
        location ^~ /owner/first-pair {
            proxy_pass http://unix:/run/tcareer-owner-first-pair.sock;
            proxy_pass_request_headers off;
            proxy_set_header Host $server_name;
            proxy_set_header X-Forwarded-Proto https;
            proxy_set_header Content-Type $http_content_type;
            proxy_set_header Origin $http_origin;
            proxy_set_header X-CSRFToken $http_x_csrftoken;
            proxy_set_header Cookie $pair_cookie;
            proxy_hide_header Set-Cookie;
            proxy_hide_header Cache-Control;
            proxy_hide_header Referrer-Policy;
            proxy_ignore_headers X-Accel-Redirect;
            proxy_next_upstream off;
            proxy_redirect off;
            proxy_buffering off;
            proxy_connect_timeout 2s;
            proxy_read_timeout 10s;
        }
""")
    return text.encode("ascii")
