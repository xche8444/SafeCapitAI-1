def get_portfolio_service():
    from .service import get_portfolio_service as _get_portfolio_service

    return _get_portfolio_service()


__all__ = ["get_portfolio_service"]
