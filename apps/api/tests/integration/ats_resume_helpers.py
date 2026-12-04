# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
async def received_pdf(client, headers, candidate_id):
    response = await client.post(f"/api/v1/lifecycle/candidates/{candidate_id}/received-resumes",
        params={"name":"synthetic.pdf"}, headers={**headers,"Content-Type":"application/pdf"},
        content=b"%PDF-1.4\nsynthetic\n%%EOF")
    assert response.status_code == 201, response.text
    return response.json()["id"]
