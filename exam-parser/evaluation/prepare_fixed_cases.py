"""Apply source-verified OCR corrections before the paired evaluation."""

from __future__ import annotations

import json
from pathlib import Path


PATH = Path(__file__).parent / "extracted_cases.json"


M06 = r"""6. 已知复数 $z$ 满足 $z=\frac{1+i}{i}$（$i$ 为虚数单位），则 $|z|=$（　　）

A. $\sqrt{2}$　B. $\sqrt{3}$　C. $\sqrt{6}$　D. $\sqrt{5}$"""

M09_GRAPH = r"""【图形信息】
取 $A(0,0,0)$、$B(2,0,0)$、$D(0,2,0)$、$A_1(0,0,2)$，则
$C(2,2,0)$、$B_1(2,0,2)$、$C_1(2,2,2)$；
$E(1,0,0)$、$F(0,1,0)$、$G(2,1,2)$。"""

M10 = r"""10. 某大学随机抽取男女学生各50人，了解其对5G相关知识的了解程度。所得分数的频率分布直方图中，各组宽度均为10：
$[30,40)$、$[40,50)$、$[50,60)$、$[60,70)$、$[70,80)$、$[80,90)$、$[90,100]$ 的频率/组距依次为
$0.004,0.008,0.020,0.028,0.020,a,0.004$。规定得分在80分以上为“比较了解”。

（1）求 $a$，并估计该大学学生对5G比较了解的概率；

（2）已知比较了解的样本中男女比例为 $4:1$。完成 $2\times2$ 列联表，并判断有多大把握认为对5G比较了解与性别有关；

（3）用分层抽样从得分在50分以下的样本中抽取6人，再从6人中随机选2人，求至少有1人得分低于40分的概率。

$K^2=\dfrac{n(ad-bc)^2}{(a+b)(c+d)(a+c)(b+d)}$，其中 $n=a+b+c+d$。
临界值表：$P(K^2\ge k_0)$ 为 $0.05,0.025,0.010,0.005,0.001$ 时，$k_0$ 分别为 $3.841,5.024,6.635,7.879,10.828$。"""


def main() -> None:
    cases = json.loads(PATH.read_text(encoding="utf-8"))
    for case in cases:
        text = case["problem_text"]
        generic = "\n\n【图形信息】\n图中未包含函数图像、几何图形、坐标轴、图表等可视化元素。"
        text = text.replace(generic, "").replace(
            "\n\n【图形信息】\n图中无函数图像、几何图形、坐标轴、图表等可视化元素。", ""
        )
        if case["id"] == "M06":
            text = M06
        elif case["id"] == "M09":
            text = text.split("【图形信息】", 1)[0].rstrip() + "\n\n" + M09_GRAPH
        elif case["id"] == "M10":
            text = M10
        elif case["id"] == "P10":
            text = "10." + text.split("10.", 1)[1]
        case["problem_text"] = text.strip()
        case["source_verified"] = True
    PATH.write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Prepared {len(cases)} source-verified cases")


if __name__ == "__main__":
    main()
