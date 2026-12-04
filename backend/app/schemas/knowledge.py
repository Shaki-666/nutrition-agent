from datetime import date
from typing import Literal
from urllib.parse import urlparse
from pydantic import BaseModel, ConfigDict, Field, model_validator

Topic = Literal['protein','carbs','fat','energy','cycle','label','units','sodium','sugar','fiber','progress']
LICENSES = {'CC-BY-4.0', 'FDA-public-domain', 'NIST-public-information', 'project-original'}
HOSTS = {'link.springer.com','www.fda.gov','www.accessdata.fda.gov','www.nist.gov','dg.cnsoc.org','www.cnsoc.org'}


class EvidenceInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    evidence_key: str = Field(pattern=r'^[a-z0-9_-]{1,100}$')
    topic: Topic
    claim_key: str = Field(pattern=r'^[a-z0-9_-]{1,80}$')
    kind: Literal['science','product_rule']
    location: str = Field(min_length=1,max_length=250)
    content: str = Field(min_length=1,max_length=700)
    search_terms: str = Field(min_length=1,max_length=250,pattern=r'^[\w\s]+$')


class DocumentInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    document_key: str = Field(pattern=r'^[a-z0-9_-]{1,80}$')
    version: str = Field(min_length=1,max_length=80)
    title: str = Field(min_length=1,max_length=250)
    institution: str = Field(min_length=1,max_length=250)
    published: str | None = Field(default=None,max_length=40)
    source_url: str | None = None
    license: str
    license_url: str | None = None
    attribution: str = Field(min_length=1,max_length=500)
    scope: str = Field(min_length=1,max_length=500)
    status: Literal['active','catalog_only','conflict'] = 'active'
    reviewed_on: date
    review_due: date
    chunks: list[EvidenceInput] = Field(default_factory=list,max_length=30)

    @model_validator(mode='after')
    def permission(self):
        if self.review_due <= self.reviewed_on:
            raise ValueError('review_due must follow review date')
        if self.status != 'catalog_only' and self.license not in LICENSES:
            raise ValueError('explicit content reuse permission required')
        if self.status == 'catalog_only' and self.chunks:
            raise ValueError('unlicensed catalogue records cannot contain excerpts')
        for url in (self.source_url,self.license_url):
            if url:
                parsed=urlparse(url)
                if parsed.scheme!='https' or parsed.username or parsed.password or parsed.query or parsed.fragment or (parsed.hostname not in HOSTS and parsed.hostname!='creativecommons.org'):
                    raise ValueError('source URLs must be reviewed public HTTPS URLs')
        if self.license != 'project-original' and self.status != 'catalog_only' and not (self.source_url and self.license_url):
            raise ValueError('external evidence needs source and permission links')
        return self


class KnowledgeEvidence(BaseModel):
    evidence_id: str
    topic: Topic
    kind: Literal['science','product_rule']
    text: str
    title: str
    institution: str
    published: str | None
    version: str
    location: str
    source_url: str | None
    license: str
    license_url: str | None
    attribution: str
    scope: str
    reviewed_on: date


class RetrievalRead(BaseModel):
    method: Literal['postgres-keywords'] = 'postgres-keywords'
    status: Literal['found','no_results','conflict','out_of_scope']
    evidence: list[KnowledgeEvidence] = Field(default_factory=list)
    notice: str


class KnowledgePlan(BaseModel):
    # Extractive generation: provider orders approved statements, never invents factual prose or references.
    model_config = ConfigDict(extra='forbid')
    evidence_ids: list[str] = Field(min_length=1,max_length=4)


class KnowledgeFact(BaseModel):
    label: str
    value: float | None
    unit: str
    basis: str


class KnowledgeAnswer(RetrievalRead):
    conclusion: str
    explanation: list[str] = Field(default_factory=list)
    facts: list[KnowledgeFact] = Field(default_factory=list)
    goal: str | None = None
    day_type: Literal['training','rest'] | None = None
    calculation_version: str | None = None
    synthesis: Literal['provider','deterministic_fallback','not_requested'] = 'not_requested'
