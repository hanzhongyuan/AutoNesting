# AutoNesting

一个可配置的简易排版工具（矩形近似 + 最小间距）。

## 输入文件格式

首行：

```txt
板材宽 板材高 [最小间距]
```

后续每行一个零件：

```txt
零件ID 宽 高 [数量]
```

支持空格、逗号、分号作为分隔符；以 `#` 开头的行会被忽略。

## 运行

```bash
python3 nesting_tool.py input.txt --output-txt result.txt --output-image result.svg --output-png result.png
```

## 输出

1. `result.txt`
   - 第一行：板材利用率（0~1）
   - 后续每行：`零件ID x y width height rotated`
   - 若放不下：`x y` 输出为 `-1 -1`

2. `result.svg`
   - 图形化显示排版结果
   - 放不下的零件在板材下方单独显示

3. `result.png`
   - PNG 格式的图形化结果（便于直接查看/传输）
   - 内容与 SVG 一致，尺寸会自动缩放到合适宽度

## 示例

```bash
python3 nesting_tool.py sample_input.txt --output-txt sample_result.txt --output-image sample_layout.svg --output-png sample_layout.png
```
