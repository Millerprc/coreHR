import {afterEach,expect,it,vi} from "vitest"
import {clearToken,onPeerLogout,storeToken,storedToken} from "./client"

afterEach(()=>{sessionStorage.clear();localStorage.clear();vi.restoreAllMocks()})
it("signals only a non-credential marker and ignores an independent login",()=>{
  storeToken("synthetic-session-A")
  const group=sessionStorage.getItem("corehr.business.tab_group")!
  const seen=vi.fn(), stop=onPeerLogout(seen)
  const signal=(value:string)=>window.dispatchEvent(new StorageEvent("storage",{key:"corehr.business.logout_group",newValue:value}))
  signal(group)
  expect(seen).toHaveBeenCalledTimes(1)
  storeToken("synthetic-session-B")
  signal(group)
  expect(seen).toHaveBeenCalledTimes(1)
  expect(storedToken()).toBe("synthetic-session-B")
  const next=sessionStorage.getItem("corehr.business.tab_group")!
  expect(next).not.toBe(group)
  const write=vi.spyOn(Storage.prototype,"setItem")
  clearToken()
  expect(write.mock.calls).toEqual([["corehr.business.logout_group",next]])
  expect(next).toMatch(/^[a-f0-9]{32}$/)
  expect(storedToken()).toBeNull()
  stop()
})
