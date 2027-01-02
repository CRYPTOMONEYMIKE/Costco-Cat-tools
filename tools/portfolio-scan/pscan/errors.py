"""HTTP error type, port of ScanHttpError in portfolio-scan v3 web src/lib/rpc.ts."""


class ScanHttpError(Exception):
    def __init__(self, message, status):
        super().__init__(message)
        self.status = status
        self.rate_limited = status == 429
