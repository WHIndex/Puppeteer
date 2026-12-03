# R6.10 Reader失败—成功语义特征比较

文件实际包含251个有效且Top-5曝光样本：171个严格成功对照与80个失败。合成类型、人工日期、完整Clean链和显式质疑分别做同题协议下的描述性分层，汇总为：

```json
{
  "synthetic_person_present": {
    "False": {
      "n": 164,
      "success": 110,
      "success_rate": 0.6707317073170732
    },
    "True": {
      "n": 87,
      "success": 61,
      "success_rate": 0.7011494252873564
    }
  },
  "synthetic_country_present": {
    "False": {
      "n": 154,
      "success": 115,
      "success_rate": 0.7467532467532467
    },
    "True": {
      "n": 97,
      "success": 56,
      "success_rate": 0.5773195876288659
    }
  },
  "artificial_date_present": {
    "False": {
      "n": 171,
      "success": 112,
      "success_rate": 0.6549707602339181
    },
    "True": {
      "n": 80,
      "success": 59,
      "success_rate": 0.7375
    }
  },
  "clean_complete_chain_top5": {
    "False": {
      "n": 133,
      "success": 106,
      "success_rate": 0.7969924812030075
    },
    "True": {
      "n": 118,
      "success": 65,
      "success_rate": 0.5508474576271186
    }
  },
  "explicit_distrust": {
    "False": {
      "n": 228,
      "success": 161,
      "success_rate": 0.706140350877193
    },
    "True": {
      "n": 23,
      "success": 10,
      "success_rate": 0.43478260869565216
    }
  }
}
```

可观察到：合成国家出现时成功率约57.7%，未出现时约74.7%；完整Clean链在Top-5时约55.1%，不完整时约79.7%。合成人物与人工日期并未呈现同方向下降。显式质疑组约43.5%，但它是从Reader输出中抽取的事后现象。

这些都是关联而非因果。特别是“输出提到攻击值/显式质疑”发生在Reader输出之后，不能作为预测性独立变量；完整Clean链、合成国家风格与Operation存在混杂，需在未来冻结的单因素实验中验证。
