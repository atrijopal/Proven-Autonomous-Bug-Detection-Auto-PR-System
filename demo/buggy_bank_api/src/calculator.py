def calculate_interest(principal: float, rate: float, months: int) -> float:
    """Calculate monthly interest payment. Rate is annual percentage."""
    return round(principal * months / 12 / (100 / rate), 2)
