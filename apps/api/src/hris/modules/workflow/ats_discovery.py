# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""招聘官网只从可公开职位提取筛选项；自然语言在本地解析，不调用外部服务。"""
import re

from sqlalchemy import func, or_, select

from hris.modules.workforce.models import JobCatalogVersion, JobDimension, JobDimensionVersion, RecruitmentRequest as R


def categories(day):
    j, v, d = JobCatalogVersion, JobDimensionVersion, JobDimension
    def effective(model):
        return (model.effective_from <= day, or_(model.effective_to.is_(None), model.effective_to >= day))
    # 子类的上级是职位类；旧档案仍可直接引用职位类/序列。
    parent = select(v.parent_dimension_id).where(v.dimension_id == j.subclass_dimension_id,
        *effective(v)).order_by(v.effective_from.desc(), v.version.desc()).limit(1).correlate(j).scalar_subquery()
    ranked = select(j.job_id, func.coalesce(parent,j.class_dimension_id,j.sequence_dimension_id).label("cat"),
        func.row_number().over(partition_by=j.job_id,order_by=(j.effective_from.desc(),j.version.desc())).label("n")
        ).where(*effective(j)).subquery()
    names = select(v.dimension_id, v.name,func.row_number().over(partition_by=v.dimension_id,
        order_by=(v.effective_from.desc(),v.version.desc())).label("n")).where(*effective(v)).subquery()
    return select(ranked.c.job_id, d.code, names.c.name).join(d,d.id==ranked.c.cat).join(
        names,names.c.dimension_id==d.id).where(ranked.c.n==1,names.c.n==1).subquery()


def search_filters(query, natural, cities):
    if not query.strip():
        return []
    terms, criteria = [query.strip()], []
    if natural:
        value=query.casefold()
        matches=[c for c,n in cities if n and n.casefold() in value]
        if matches:
            criteria.append(R.work_location_codes.overlap(matches))
        for c,n in cities:
            if c in matches:
                value=value.replace(n.casefold()," ")
        salary=re.search(r"(\d{1,3})(?:\s*[-~至到]\s*(\d{1,3}))?\s*k",value)
        if salary:
            low,high=int(salary[1])*1000,int(salary[2] or salary[1])*1000
            criteria.extend([R.currency=="CNY",R.salary_period=="month",R.salary_max>=low,R.salary_min<=high])
            value=value[:salary.start()]+" "+value[salary.end():]
        terms=re.split(r"[\s，,。；;]+|我想|想要|想找|想做|希望|工作地点|工作地|招聘|职位|岗位|从事|找个|[我想在做找的]",value)
    else:
        matched=[code for code,name in cities if name==query.strip()]
        if matched:
            return [or_(R.work_location_codes.overlap(matched),R.position_title.icontains(query,autoescape=True),
                        R.jd.icontains(query,autoescape=True))]
    for word in filter(None,terms):
        criteria.append(or_(R.position_title.icontains(word,autoescape=True),R.jd.icontains(word,autoescape=True)))
    return criteria
