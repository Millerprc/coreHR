# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""Check rendered candidate layouts in Chrome without a real candidate session.

Usage: python scripts/check-careers-layout.py [http://host:5180/careers.html] [preview.png]
Requires Python Playwright and Chrome. All candidate API responses are synthetic.
"""
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright


def stub(route):
    path = route.request.url.split("?")[0].rsplit("/", 1)[-1]
    campus = parse_qs(urlsplit(route.request.url).query).get("type_code") == ["CAMPUS"]
    city = {"code":"SH","name":"上海"}
    titles = ["软件研发实习生","产品运营实习生"] if campus else ["高级研发工程师","产品经理","数据分析师"]
    jobs = [{"id":str(i),"position_title":title,"department":"研发中心" if i==0 else "产品中心",
             "salary_min":10000+i*2000,"salary_max":20000+i*2000,"salary_period":"month","currency":"CNY",
             "jd":"参与业务系统建设，与跨职能团队共同设计和交付产品。",
             "recruitment_type_code":"CAMPUS" if campus else "SOCIAL","work_locations":[city],
             "requested_count":2,"published_at":"2026-12-01T03:00:00Z","valid_to":"2027-06-30"} for i,title in enumerate(titles)]
    data = {
        "jobs":{"items":jobs,"total":len(jobs),"interview_busy":False},
        "discovery":{"open_jobs":5,"new_this_month":3,"cities":1,"categories":[{"code":"TECH","name":"技术"}],"locations":[city]},
        "campus-batches":{"items":[{"name":"2027 届校园招聘","code":"CAMPUS_TEST","valid_from":"2026-09-01","valid_to":"2027-06-30","open_jobs":2,"city_names":["上海"]}]},
        "messages": {"items":[{"id":"mail","title":"布局测试通知","position_title":"助理","body":"应聘进度已更新。",
                               "created_at":"2026-12-03T00:00:00Z","read_at":None}],"total":1,"unread_count":1},
        "profile": {"display_name": "布局验收", "phone": "000****0001"},
        "account": {"phone": "000****0001", "email": None, "has_password": False},
        "resume-files": {"items": [{"id": "sample", "name": "履历附件" * 12 + ".pdf", "is_default": True}]},
        "applications": {"items": [{"id": "sample", "position_title": "助理", "status": "active",
                                    "status_label": "已投递", "attempt_no": 1, "created_at": "2026-12-03T00:00:00Z"}],
                         "total": 1, "counts": {"active": 1, "total": 1, "interview": 0, "passed": 0, "ended": 0}},
    }
    route.fulfill(json=data.get(path, {"items": [], "total": 0, "categories": [], "locations": []}))


def check(url, preview=None, gallery=None):
    out=Path(gallery) if gallery else None
    if out:
        out.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for width in (1440, 1280, 1024, 960, 800, 768, 760, 390):
            page = browser.new_page(viewport={"width": width, "height": 900})
            def capture(name):
                if out and width in (1440,390):
                    page.evaluate("document.fonts.ready")
                    page.screenshot(path=out/(name+".png"),full_page=width==1440,animations="disabled")
            if width==390:
                page.set_viewport_size({"width":390,"height":844})
            def data(route):
                if width==1440 and route.request.url.endswith("/resume-files"):
                    route.fulfill(json={"items":[{"id":"sample","name":"产品经理_个人简历.pdf","is_default":True}]})
                else:
                    stub(route)
            page.route("**/api/v1/ats/portal/**", data)
            page.add_init_script("sessionStorage.setItem('corehr.careers.demo.session','layout-only')")
            page.goto(url, wait_until="networkidle")
            pc = width >= 761
            nav = page.get_by_role("navigation").first
            if pc:
                for label, key in (("首页","home"),("社会招聘","social"),("校园招聘","campus")):
                    nav.get_by_role("button", name=label, exact=True).click()
                    page.locator(".page-"+key).wait_for()
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width,label)
                    if key=="social": page.get_by_text("高级研发工程师",exact=True).first.wait_for()
                    if key=="campus": page.get_by_role("button",name="进入批次").first.wait_for()
                    capture("pc-"+key)
                page.get_by_role("button",name="进入批次").first.click()
                page.locator(".page-batch").wait_for()
                page.get_by_text("软件研发实习生",exact=True).first.wait_for()
                capture("pc-batch")
            else:
                page.get_by_role("heading",name="发现职位").wait_for()
                page.get_by_text("高级研发工程师",exact=True).first.wait_for()
                capture("mobile-social")
                page.get_by_role("tab",name="校招").click()
                page.get_by_text("软件研发实习生",exact=True).first.wait_for()
                capture("mobile-campus")
            page.get_by_role("navigation").get_by_role("button", name="个人中心" if pc else "我的", exact=True).click()
            page.get_by_text("布局验收", exact=True).wait_for()
            if pc:
                page.get_by_text("助理", exact=True).wait_for()
            errors = page.evaluate("""() => {
                const bounds = e => e.getBoundingClientRect();
                const errors = [];
                const profile = document.querySelector('.cp-wrap');
                const parent = bounds(profile.parentElement);
                for (const el of profile.querySelectorAll('button,.cp-menu')) {
                    const r = bounds(el);
                    if (r.width && (r.left < parent.left - 1 || r.right > parent.right + 1))
                        errors.push(el.textContent.trim().slice(0,14) + ' exceeds profile column');
                    const history = document.getElementById('pc-history');
                    if (history) {
                        const h = bounds(history);
                        if (r.left < h.right && r.right > h.left+1 && r.top < h.bottom && r.bottom > h.top)
                            errors.push('overlaps application summary');
                    }
                }
                const nav = document.querySelector('.portal-nav');
                if (nav && getComputedStyle(nav).position !== 'fixed') errors.push('mobile nav not docked');
                if (document.documentElement.scrollWidth > innerWidth) errors.push('horizontal overflow');
                return errors;
            }""")
            if preview and width==1440:
                page.screenshot(path=preview, full_page=True)
            capture("pc-profile" if pc else "mobile-me")
            if pc:
                page.get_by_role("button",name="账号菜单").click()
                page.get_by_role("menuitem",name="我的消息",exact=False).click()
            else:
                nav.get_by_role("button",name="消息",exact=False).click()
            page.get_by_text("布局测试通知",exact=True).wait_for()
            if not pc: capture("mobile-inbox")
            inbox = page.locator(".inbox-list")
            assert inbox.evaluate("""box => {
                const rect = box.getBoundingClientRect(), parent = box.parentElement;
                const p = parent.getBoundingClientRect(), css = getComputedStyle(parent);
                const row = box.querySelector('.mail-item').getBoundingClientRect();
                return Math.abs(rect.left - p.left - parseFloat(css.paddingLeft)) < 2
                    && Math.abs(rect.right - p.right + parseFloat(css.paddingRight)) < 2
                    && Math.abs(row.width - rect.width) < 2;
            }"""), (width, "inbox does not fill available content")
            page.get_by_text("退出登录",exact=True).wait_for(state="hidden")
            page.get_by_role("button",name="账号菜单").click()
            page.get_by_role("menuitem",name="退出登录").wait_for()
            assert page.evaluate("!!sessionStorage.getItem('corehr.careers.demo.session')")
            page.get_by_role("menuitem",name="退出登录").click()
            page.get_by_role("button",name="登录",exact=True).wait_for()
            page.close()
            assert not errors, (width, errors)
            print(f"{width}px OK")
        browser.close()
    if out:
        from PIL import Image, ImageDraw, ImageFont
        from PIL.ImageOps import contain
        grid=Image.new("RGB",(1388,1280),"#f2f3f4")
        draw=ImageDraw.Draw(grid)
        face=Path("C:/Windows/Fonts/msyh.ttc")
        font=ImageFont.truetype(str(face),18) if face.exists() else ImageFont.load_default(size=18)
        groups=[("pc-home","PC · 首页"),("pc-social","PC · 社会招聘"),("pc-campus","PC · 校园招聘"),
                ("pc-batch","PC · 批次职位"),("pc-profile","PC · 个人中心"),("mobile-social","手机 · 社招"),
                ("mobile-campus","手机 · 校招"),("mobile-inbox","手机 · 消息"),("mobile-me","手机 · 我的")]
        for i,(name,label) in enumerate(groups):
            x,y=18+i%3*456,16+i//3*418
            draw.rectangle((x,y,x+440,y+403),fill="white")
            draw.text((x+12,y+9),label,font=font,fill="#202123")
            with Image.open(out/(name+".png")) as img:
                thumb=contain(img.convert("RGB"),(416,353),method=Image.Resampling.LANCZOS)
                grid.paste(thumb,(x+(440-thumb.width)//2,y+40))
        grid.save(out/"index.png")


if __name__ == "__main__":
    check(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5173/careers.html",
          sys.argv[2] if len(sys.argv)>2 else None,sys.argv[3] if len(sys.argv)>3 else None)
