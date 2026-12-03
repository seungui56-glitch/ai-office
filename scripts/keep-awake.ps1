# 서버가 "할 일이 남아 있는 동안"만 자동으로 실행합니다. 이 스크립트가 떠 있는 동안 Windows가 절전으로 들어가지 않습니다.
$sig = '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
$api = Add-Type -MemberDefinition $sig -Name Power -Namespace AiOffice -PassThru
while ($true) {
  # ES_CONTINUOUS (0x80000000) | ES_SYSTEM_REQUIRED (0x00000001)
  [void]$api::SetThreadExecutionState([uint32]2147483649)
  Start-Sleep -Seconds 30
}
