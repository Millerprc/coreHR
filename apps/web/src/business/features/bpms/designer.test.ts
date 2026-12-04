// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-20261201: synthetic conditions and sorting regressions.
import { describe, expect, it } from "vitest"
import { emptyDefinition, matches, moveItem, newField, newNode, renameField, normalizeValues } from "./designer"
describe("BPMS designer",()=>{
  it("reorders without mutating source",()=>{const source=[1,2,3];expect(moveItem(source,0,2)).toEqual([2,3,1]);expect(source).toEqual([1,2,3]);expect(moveItem(source,-1,1)).toBe(source)})
  it("creates independent valid structural defaults",()=>{expect(emptyDefinition().schema_version).toBe(1);expect(newField("text").key).not.toBe(newField("text").key)})
  it("creates node identifiers accepted by the canonical contract",()=>{expect(newNode("approval").id).toMatch(/^[A-Za-z][A-Za-z0-9_]{0,79}$/)})
  it("normalizes empty values before visibility without dropping zero or false",()=>{const values=normalizeValues({text:"",number:null,multi:[],zero:0,flag:false});expect(values).toEqual({zero:0,flag:false});expect(matches({mode:"all",rules:[{field:"text",operator:"exists",value:null}]},values)).toBe(false)})
  it("renames field references without leaving dangling permissions",()=>{const value=emptyDefinition();value.fields=[{...newField("person"),key:"employee"}];value.nodes[0].field_permissions={employee:"hidden"};const next=renameField(value,"employee","person_id");expect(next.fields[0].key).toBe("person_id");expect(next.nodes[0].field_permissions).toEqual({person_id:"hidden"});expect(renameField(value,"employee","bad-key")).toBe(value)})
  it("does not coerce comparison values",()=>{const c={mode:"all" as const,rules:[{field:"amount",operator:"gt" as const,value:10}]};expect(matches(c,{amount:11})).toBe(true);expect(matches(c,{amount:"11"})).toBe(false)})
  it("supports all/any and missing values",()=>{expect(matches({mode:"all",rules:[{field:"x",operator:"exists",value:null}]},{})).toBe(false);expect(matches(null,{})).toBe(true);expect(matches({mode:"any",rules:[{field:"x",operator:"eq",value:1},{field:"y",operator:"eq",value:2}]},{y:2})).toBe(true)})
})
