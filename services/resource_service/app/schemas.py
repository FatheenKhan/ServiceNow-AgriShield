from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_serializer, model_validator

from shared.scenarios.framework import ScenarioActivationBase
from shared.schemas.events import AnomalyType
from shared.utilities.ids import CORRELATION_ID_PATTERN, OFFICER_ID_PATTERN, RESOURCE_ID_PATTERN, SCENARIO_ID_PATTERN
from shared.utilities.time import to_iso_utc


class ResourceCategory(str, Enum):
    TREATMENT_SUPPLY = "TREATMENT_SUPPLY"
    EQUIPMENT = "EQUIPMENT"
    FERTILIZER = "FERTILIZER"


class RequestType(str, Enum):
    TREATMENT_SUPPLY = "TREATMENT_SUPPLY"   # issue stock from the depot
    EQUIPMENT = "EQUIPMENT"                 # issue equipment from the depot
    PROCUREMENT = "PROCUREMENT"             # buy stock; fulfilment adds it to the depot
    FIELD_OFFICER = "FIELD_OFFICER"         # assign a field officer


class RequestStatus(str, Enum):
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    FULFILLED = "FULFILLED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


TERMINAL = {RequestStatus.FULFILLED, RequestStatus.REJECTED, RequestStatus.CANCELLED}
TRANSITIONS = {
    RequestStatus.SUBMITTED: {RequestStatus.APPROVED, RequestStatus.REJECTED, RequestStatus.CANCELLED},
    RequestStatus.APPROVED: {RequestStatus.FULFILLED, RequestStatus.CANCELLED},
}


class InventoryItemResponse(BaseModel):
    resource_id: str
    farm_id: str
    name: str
    category: ResourceCategory
    unit: str
    quantity_available: float
    reorder_level: float
    below_reorder_level: bool
    treats: list[AnomalyType]
    application_rate_per_acre: float | None
    is_simulated: bool


class InventoryListResponse(BaseModel):
    count: int
    items: list[InventoryItemResponse]


class OfficerResponse(BaseModel):
    officer_id: str
    farm_id: str
    name: str
    specialisation: str
    available: bool
    assigned_request_id: str | None
    is_simulated: bool


class OfficerListResponse(BaseModel):
    count: int
    officers: list[OfficerResponse]


class TreatmentOption(BaseModel):
    resource_id: str
    name: str
    unit: str
    application_rate_per_acre: float
    required_quantity: float
    available_quantity: float
    shortfall: float
    sufficient: bool


class TreatmentPlanResponse(BaseModel):
    farm_id: str
    anomaly_type: AnomalyType
    affected_area_acres: float
    recommended: TreatmentOption | None
    options: list[TreatmentOption]
    stock_status: str  # SUFFICIENT | INSUFFICIENT | NO_TREATMENT_IN_STOCK
    rule_source: str = "DETERMINISTIC_RULES"
    note: str = "Simulated demonstration application rates, not agronomic advice."


class RequestLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resource_id: str = Field(pattern=RESOURCE_ID_PATTERN)
    quantity: float = Field(gt=0, le=100000)


class ResourceRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farm_id: str = Field(pattern=r"^FARM-[0-9]{3,6}$")
    request_type: RequestType
    lines: list[RequestLine] = Field(default_factory=list, max_length=20)
    officer_id: str | None = Field(default=None, pattern=OFFICER_ID_PATTERN)
    purpose: str = Field(min_length=3, max_length=500)
    incident_number: str | None = Field(default=None, max_length=40, examples=["AGRI0001002"])
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=100)
    scenario_id: str | None = Field(default=None, pattern=SCENARIO_ID_PATTERN)
    correlation_id: str | None = Field(default=None, pattern=CORRELATION_ID_PATTERN)

    @model_validator(mode="after")
    def _shape(self) -> "ResourceRequestCreate":
        if self.request_type == RequestType.FIELD_OFFICER:
            if self.officer_id is None or self.lines:
                raise ValueError("FIELD_OFFICER requests need officer_id and no lines")
        else:
            if not self.lines or self.officer_id is not None:
                raise ValueError(f"{self.request_type.value} requests need lines and no officer_id")
            ids = [line.resource_id for line in self.lines]
            if len(ids) != len(set(ids)):
                raise ValueError("each resource_id may appear once")
        return self


class ResourceRequestUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: RequestStatus
    approval_reference: str | None = Field(default=None, min_length=3, max_length=100, description="ServiceNow approval record (required to approve).")
    notes: str | None = Field(default=None, max_length=1000)


class RequestLineResponse(BaseModel):
    resource_id: str
    name: str
    unit: str
    quantity: float
    available_quantity: float
    shortfall: float


class ResourceRequestResponse(BaseModel):
    request_id: str
    farm_id: str
    request_type: RequestType
    status: RequestStatus
    lines: list[RequestLineResponse]
    officer_id: str | None
    stock_sufficient: bool
    procurement_required: bool
    purpose: str
    incident_number: str | None
    requested_by: str
    approval_reference: str | None
    scenario_id: str | None
    correlation_id: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    fulfilled_at: datetime | None
    duplicate_request: bool = False
    simulated: bool = True

    @field_serializer("created_at", "updated_at", "fulfilled_at")
    def _ts(self, value: datetime | None) -> str | None:
        return to_iso_utc(value)


class ResourceRequestListResponse(BaseModel):
    count: int
    requests: list[ResourceRequestResponse]


# ---- scenario activation -------------------------------------------------

class ScenarioInventoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resource_id: str = Field(pattern=RESOURCE_ID_PATTERN)
    name: str = Field(min_length=2, max_length=100)
    category: ResourceCategory
    unit: str = Field(min_length=1, max_length=16)
    quantity_available: float = Field(ge=0, le=100000)
    reorder_level: float = Field(default=0, ge=0)
    treats: list[AnomalyType] = Field(default_factory=list)
    application_rate_per_acre: float | None = Field(default=None, gt=0, le=1000)


class ScenarioOfficer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    officer_id: str = Field(pattern=OFFICER_ID_PATTERN)
    name: str = Field(min_length=2, max_length=100)
    specialisation: str = Field(min_length=2, max_length=40)
    available: bool = True


class TreatmentCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    anomaly_type: AnomalyType
    affected_area_acres: float = Field(gt=0, le=100000)


class ResourceScenarioState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inventory: list[ScenarioInventoryItem] = Field(default_factory=list, max_length=30)
    officers: list[ScenarioOfficer] = Field(default_factory=list, max_length=20)
    treatment_check: TreatmentCheck | None = None

    @model_validator(mode="after")
    def _unique(self) -> "ResourceScenarioState":
        for name, values in (("resource_id", [i.resource_id for i in self.inventory]), ("officer_id", [o.officer_id for o in self.officers])):
            if len(values) != len(set(values)):
                raise ValueError(f"{name} values must be unique")
        return self


class ResourceScenarioActivation(ScenarioActivationBase):
    state: ResourceScenarioState
