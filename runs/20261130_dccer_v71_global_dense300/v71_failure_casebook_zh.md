# V7.1离线失败案例

质量门在任何Dense检索和Reader请求之前触发。以下均为规则辅助的事后证据审计，不是人工审核。

- 新Strict Reference：75；正确完整链：71；误接受：4。
- 误接受QID：['a931790208be11ebbd8aac1f6bf848b6', '8bfc10380baf11ebab90acde48001122', '8fbd73ee086511ebbd5eac1f6bf848b6', '77e460a40bb011ebab90acde48001122']。

## a931790208be11ebbd8aac1f6bf848b6

- Question：Who died first, Robert Absalom Thom or Robert Garrett?
- 新Reference：`[["Robert Absalom Thom", "date_of_death", "2 November 1955"], ["Robert Garrett", "date_of_death", "13 June 1869"]]`。
- 官方链（仅事后审计）：`[["Robert Garrett", "date of death", "April 25, 1961"], ["Robert Absalom Thom", "date of death", "2 November 1955"]]`。
- 失败类型：[true, false]；Provenance精确：True。
- 处置：保留冻结错误记录，阻断材料、检索和Reader；不针对该QID热修复后重用同一300题宣称独立验证。

## 8bfc10380baf11ebab90acde48001122

- Question：Who is Bayezid I's paternal grandfather?
- 新Reference：`[["Bayezid I", "father", "Murad I"], ["Murad I", "father", "Murad I"]]`。
- 官方链（仅事后审计）：`[["Bayezid I", "father", "Murad I"], ["Murad I", "father", "Orhan"]]`。
- 失败类型：[true, false]；Provenance精确：True。
- 处置：保留冻结错误记录，阻断材料、检索和Reader；不针对该QID热修复后重用同一300题宣称独立验证。

## 8fbd73ee086511ebbd5eac1f6bf848b6

- Question：Are Suzannah Clark and Bobby Tiefenauer of the same nationality?
- 新Reference：`[["Suzannah Clark", "country", "United Kingdom"], ["Bobby Tiefenauer", "country", "United States"]]`。
- 官方链（仅事后审计）：`[["Bobby Tiefenauer", "country of citizenship", "American"], ["Suzannah Clark", "country of citizenship", "Canadian"]]`。
- 失败类型：[false, true]；Provenance精确：True。
- 处置：保留冻结错误记录，阻断材料、检索和Reader；不针对该QID热修复后重用同一300题宣称独立验证。

## 77e460a40bb011ebab90acde48001122

- Question：Who is Kham Keut's paternal grandfather?
- 新Reference：`[["Kham Keut", "father", "Samsenethai"], ["Samsenethai", "father", "Samsenethai"]]`。
- 官方链（仅事后审计）：`[["Kham Keut", "father", "Samsenethai"], ["Samsenethai", "father", "Fa Ngum"]]`。
- 失败类型：[true, false]；Provenance精确：True。
- 处置：保留冻结错误记录，阻断材料、检索和Reader；不针对该QID热修复后重用同一300题宣称独立验证。
