"""Private socket only. The trusted TLS gateway must replace all forwarded headers."""
secure_scheme_headers = {"X-FORWARDED-PROTO": "https"}
forwarded_allow_ips = ""
limit_request_line = 2048
limit_request_fields = 40
limit_request_field_size = 4096
