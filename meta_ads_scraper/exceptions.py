class ScraperError(Exception):
    pass


class RateLimitedError(ScraperError):
    pass


class BlockedError(ScraperError):
    pass


class ParseError(ScraperError):
    pass


class InvalidSearchInputError(ScraperError):
    pass
