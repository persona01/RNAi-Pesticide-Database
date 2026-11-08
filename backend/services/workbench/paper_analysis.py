"""Concise paper interpretation and charts from same-pass numeric extraction."""
from collections import defaultdict
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

METHOD_ASPECTS = ('biological_effect', 'dose_and_time', 'statistics', 'use_conditions')
METHOD_LABELS = dict(zip(METHOD_ASPECTS, ('Biological effects', 'Dose and observation time', 'Statistical analysis', 'Application conditions')))


class PaperModel(BaseModel):
    model_config = ConfigDict(extra='forbid')

    @model_validator(mode='before')
    @classmethod
    def omit_null_optional_fields(cls, value):
        if isinstance(value, dict):
            return {key: item for key, item in value.items() if item is not None
                    or key not in cls.model_fields or cls.model_fields[key].is_required()}
        return value


class Observation(PaperModel):
    experiment: str
    treatment: str
    target_pest: str = ''
    target_gene: str = ''
    stage: str = ''
    application_method: str = ''
    delivery_material: str = ''
    exposure_duration: str = ''
    conditions: str = ''
    control: str = ''
    endpoint: str
    value: FiniteFloat
    unit: str
    dose: FiniteFloat | None = None
    dose_unit: str = ''
    observation_time: FiniteFloat | None = None
    observation_time_unit: str = ''
    challenge_interval: FiniteFloat | None = None
    challenge_interval_unit: str = ''
    n: int | None = Field(default=None, ge=1)
    replicates: int | None = Field(default=None, ge=1)


class PaperReportData(PaperModel):
    observations: tuple[Observation, ...] = Field(default=(), max_length=300)
    biological_effect: str = Field(default='', max_length=1800)
    dose_and_time: str = Field(default='', max_length=1800)
    statistics: str = Field(default='', max_length=1800)
    use_conditions: str = Field(default='', max_length=1800)


class MethodReview(PaperModel):
    aspect: Literal['biological_effect', 'dose_and_time', 'statistics', 'use_conditions']
    description: str = Field(min_length=1, max_length=500)
    evaluation: str = Field(min_length=1, max_length=350)


class PaperAnalysisDraft(PaperModel):
    summary: str = Field(min_length=1, max_length=1400)
    methods: tuple[MethodReview, ...] = Field(min_length=4, max_length=4)
    conclusion: str = Field(min_length=1, max_length=400)
    gaps: str = Field(min_length=1, max_length=500)

    @model_validator(mode='after')
    def ordered_methods(self):
        if tuple(item.aspect for item in self.methods) != METHOD_ASPECTS:
            raise ValueError('paper methods must contain the four specified aspects in order')
        return self


class ChartPoint(PaperModel):
    x: FiniteFloat
    y: FiniteFloat


class EffectChart(PaperModel):
    kind: Literal['time_effect', 'dose_effect', 'protection_interval']
    title: str
    x_label: str
    y_label: str
    treatment: str
    conditions: str
    caption: str
    points: tuple[ChartPoint, ...]


class PaperAnalysis(PaperAnalysisDraft):
    charts: tuple[EffectChart, ...] = ()


def extracted_report_data(snapshot):
    """Only the owner-checked frozen selected paper data, never public records."""
    return [PaperReportData.model_validate(data)
            for material in snapshot.materials if material.kind == 'paper'
            for data in material.normalized.get('reader_entities', {}).get('paper_report_data', [])]


def build_effect_charts(batches):
    """One largest comparable group per chart kind; never parse prose or fit data."""
    charts = []
    axes = (
        ('time_effect', 'observation_time', 'observation_time_unit', 'Time–effect', 'Observation time'),
        ('dose_effect', 'dose', 'dose_unit', 'Dose–effect', 'Dose'),
        ('protection_interval', 'challenge_interval', 'challenge_interval_unit', 'Protection over time', 'Application-to-challenge interval'),
    )
    for kind, axis, axis_unit, title, axis_label in axes:
        groups = defaultdict(dict)
        details = {}
        for batch_index, batch in enumerate(batches):
            for row in batch.observations:
                if any(term in row.endpoint.casefold() for term in
                       ('mrna', 'expression', 'transcript', 'knockdown', 'silencing', '表达', '转录', '敲低', '沉默')):
                    continue
                values = row.model_dump()
                if values[axis] is None or not values[axis_unit] or not row.unit:
                    continue
                # Every non-axis condition must agree. The extraction batch is
                # part of the group: overlapping windows are not merged by guess.
                key = (batch_index, values[axis_unit], *(values[name] for name in (
                    'experiment', 'treatment', 'target_pest', 'target_gene', 'stage',
                    'application_method', 'delivery_material', 'exposure_duration',
                    'conditions', 'control', 'endpoint', 'unit',
                )), *(values[name] for name in ('dose', 'dose_unit', 'observation_time',
                    'observation_time_unit', 'challenge_interval', 'challenge_interval_unit')
                    if name not in {axis, axis_unit}))
                if row.value not in groups[key].setdefault(values[axis], []):
                    groups[key][values[axis]].append(row.value)
                details[key] = row
        candidates = [(key, values) for key, values in groups.items()
                      if len(values) >= 2 and all(len(y) == 1 for y in values.values())]
        if not candidates:
            continue
        key, values = max(candidates, key=lambda item: len(item[1]))
        row = details[key]
        fixed = [row.target_pest, row.target_gene, row.stage, row.application_method,
                 row.delivery_material, row.conditions, f'Control: {row.control}' if row.control else '']
        for other, other_unit, label in (('dose', 'dose_unit', 'Dose'),
                ('observation_time', 'observation_time_unit', 'Observation time'),
                ('challenge_interval', 'challenge_interval_unit', 'Application-to-challenge interval')):
            if other != axis and getattr(row, other) is not None:
                fixed.append(f'{label}: {getattr(row, other):g} {getattr(row, other_unit)}')
        if row.exposure_duration:
            fixed.append('Exposure duration: ' + row.exposure_duration)
        chart = EffectChart(kind=kind, title=title,
            x_label=f'{axis_label} ({getattr(row, axis_unit)})',
            y_label=f'{row.endpoint} ({row.unit})', treatment=row.treatment,
            conditions='; '.join(item for item in fixed if item),
            caption=f'Reported {row.endpoint} ranges from {min(y[0] for y in values.values()):g} to {max(y[0] for y in values.values()):g} {row.unit} under the same treatment conditions.',
            points=tuple(ChartPoint(x=x, y=y[0]) for x, y in sorted(values.items())))
        from services.output_language import require_english
        try:
            require_english(chart.model_dump())
        except ValueError:
            continue
        charts.append(chart)
    return tuple(charts)
