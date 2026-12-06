from pydantic import BaseModel, Field


class ScannerDeviceRead(BaseModel):
    device_id: str
    name: str


class ScannerScanRequest(BaseModel):
    scanner_id: str = Field(min_length=1, max_length=1024)
