import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

titles, singles, triples = json.loads(r'[["\u55ae\u6839 K\uff5c\u4e0b\u8dcc\u5f8c\u7684\u56db\u7a2e\u53cd\u5f48\u7d50\u69cb","\u4e09\u6839 K\uff5c\u7b49\u7b2c\u4e09\u6839\u6536\u76e4\u624d\u78ba\u8a8d"],[["\u73fe\u884c\u6536\u4f4e\u69cc\u5b50",[[8,9,2,7]],"\u9577\u4e0b\u5f71\uff0c\u6536\u76e4\u4f4e\u65bc\u958b\u76e4",null],["\u873b\u8713\u5341\u5b57",[[8,8.3,2,8.05]],"\u958b\u6536\u63a5\u8fd1\uff0c\u9577\u4e0b\u5f71",null],["\u5012\u69cc",[[4,9,3.8,4.8]],"\u9577\u4e0a\u5f71\uff0c\u4e0b\u5f71\u77ed",null],["\u591a\u982d\u6349\u8170\u5e36\u7dda",[[3,9,2.9,8.5]],"\u63a5\u8fd1\u4f4e\u9ede\u958b\u76e4\uff0c\u9577\u5be6\u9ad4\u6536\u9ad8",null]],[["\u6668\u661f",[[9,9.4,4.5,5],[4.2,4.4,2.8,3.8],[4.5,8.5,4.2,8]],"\u7b2c\u4e09\u6839\u6536\u56de\u9996\u68d2\u5be6\u9ad4\u4e2d\u9ede",7],["\u5341\u5b57\u6668\u661f",[[9,9.4,4.5,5],[3.8,4.4,2.8,3.85],[4.4,8.1,4.2,7.7]],"\u4e2d\u592e\u662f\u5341\u5b57\uff0c\u7b2c\u4e09\u6839\u6536\u56de",7],["\u591a\u982d\u68c4\u5b30",[[9,9.4,5,5.3],[3.4,4,2.8,3.45],[4.6,8.4,4.4,8]],"\u4e2d\u592e\u5341\u5b57\u8207\u5169\u5074\u5f71\u7dda\u7686\u9694\u958b",null],["\u4e09\u5167\u5347",[[9,9.5,3.5,4],[5,7.1,4.7,6.8],[6.6,10.6,6.4,10.1]],"\u5167\u5305\u5f8c\uff0c\u7b2c\u4e09\u6839\u6536\u904e\u9996\u68d2\u958b\u76e4",9],["\u4e09\u5916\u5347",[[7.8,8.2,4.5,5],[4.4,9,4,8.5],[8.2,10.4,7.8,10]],"\u7b2c\u4e8c\u6839\u541e\u6c92\uff0c\u7b2c\u4e09\u6839\u518d\u6536\u9ad8",8.5],["\u7d05\u4e09\u5175",[[3.8,6.1,3.5,5.8],[5,8.1,4.8,7.8],[7,10.4,6.8,10.1]],"\u4e09\u6839\u9ad8\u6536\uff0c\u6536\u76e4\u9010\u6839\u4e0a\u79fb",null],["\u5357\u65b9\u4e09\u661f",[[9.2,9.2,3,5.6],[8,8,3.7,5.7],[6.3,6.3,5.5,5.5]],"\u4e09\u6839\u6536\u4f4e\uff0c\u8dcc\u52e2\u9010\u6b65\u6536\u6582",null],["\u4e09\u661f\u5e95",[[5.6,6.5,5.1,5.63],[3.8,4.4,3.2,3.83],[5,5.7,4.6,5.03]],"\u4e09\u6839\u5341\u5b57\uff0c\u4e2d\u592e\u4f4d\u7f6e\u6700\u4f4e",null],["\u7368\u7279\u4e09\u6cb3\u5e95",[[9.5,9.8,4.6,5.1],[7.7,8.1,2.8,5.4],[4.6,5.1,4.3,4.95]],"\u7b2c\u4e8c\u6839\u63a2\u4f4e\uff0c\u7b2c\u4e09\u6839\u5c0f\u5be6\u9ad4\u6536\u9ad8",null],["\u593e\u5fc3\u7dda",[[8.3,8.6,4.4,5],[5.7,8.9,5.5,8.5],[8.8,9.1,4.7,5]],"\u9996\u5c3e\u6536\u76e4\u63a5\u8fd1\u540c\u4e00\u652f\u6490",5]]]')
out = Path(__file__).resolve().parents[3] / "docs/research/rebound_20261127"
plt.rcParams["font.family"] = ["Microsoft JhengHei", "DejaVu Sans"]
for index, (items, rows, cols, size) in enumerate(((singles, 1, 4, (14, 4.6)),
                                                   (triples, 2, 5, (16, 7.5)))):
    fig, axes = plt.subplots(rows, cols, figsize=size, layout="constrained", squeeze=False)
    fig.set_facecolor("#eef2f3")
    fig.suptitle(titles[index], fontsize=22, color="#183737")
    for ax, (name, candles, note, line) in zip(axes.flat, items):
        ax.set(xlim=(0, 4), ylim=(0, 11.6), xticks=[], yticks=[], facecolor="white")
        ax.set_title(name, fontsize=15, color="#183737", pad=10)
        for spine in ax.spines.values():
            spine.set_color("#d8e4e4")
        xx = [2] if len(candles)==1 else [1,2,3]
        if line is not None:
            ax.hlines(line, .35, 3.65, color="#748591", linestyle="--", linewidth=1.3)
        for x,(o,h,l,c) in zip(xx,candles):
            color = "#bc433f" if c>o else "#237158"
            if abs(c-o)<.1:
                color = "#344759"
            ax.vlines(x,l,h,color=color,linewidth=2)
            ax.add_patch(Rectangle((x-.24,min(o,c)),.48,abs(c-o),
                                   facecolor=color,edgecolor=color,linewidth=1.7))
        ax.text(2,.75,note,ha="center",va="center",fontsize=10,color="#354e53")
    fig.savefig(out / ("bullish_single_candles.png" if index==0 else "bullish_three_candles.png"), dpi=155)
    plt.close(fig)
