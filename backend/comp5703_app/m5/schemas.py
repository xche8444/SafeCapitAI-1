from typing import List, Optional
from pydantic import BaseModel, Field


class ReasonTag(BaseModel):
    label: str
    value: Optional[str] = None


class CompanyInsightInput(BaseModel):
    companyId: str
    companyName: Optional[str] = None
    year: int
    summary: Optional[str] = None
    aiExplanation: Optional[str] = None
    riskLevel: Optional[str] = None
    riskState: Optional[str] = None
    confidenceLevel: Optional[str] = None
    previousFiscalYear: Optional[int] = None
    previousYearAssets: Optional[float] = None
    previousYearLiabilities: Optional[float] = None
    previousYearEquity: Optional[float] = None
    reasonTags: List[ReasonTag] = Field(default_factory=list)
    topRiskDrivers: List[ReasonTag] = Field(default_factory=list)
    evidenceLinks: List[str] = Field(default_factory=list)


class CompanyInsightOutput(CompanyInsightInput):
    explanationShort: str
    policyFlags: dict
