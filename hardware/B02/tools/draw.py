"""Render the standalone wiring sheets and BOM from UTF-8 CSV."""
import csv,html
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def table(name):
    with (root/name).open(encoding="utf-8-sig",newline="") as f:
        rows=list(csv.reader(f))
    assert len({row[0] for row in rows})==len(rows)
    assert all(len(row)==len(rows[0]) for row in rows)
    return '<table>'+''.join('<tr>'+''.join('<td>'+html.escape(col)+'</td>' for col in row)+'</tr>' for row in rows)+'</table>'

def lane(left,mid,right,kind='sig'):
    return f'<div class="lane {kind}"><b>{left}</b><span>{mid}</span><b>{right}</b></div>'

s="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>凌渊计划 B02 · 台架接线</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#e8edf1;color:#122f45;font:15px/1.5 "Segoe UI","Microsoft YaHei",sans-serif}
main{margin:22px auto;background:white;max-width:1130px;padding:30px 40px}
header{display:flex;align-items:center;justify-content:space-between;background:#102f46;color:white;padding:14px 20px;font-weight:bold;font-size:20px}
header small{color:#89e1cb;font-size:14px}h2{font-size:18px;margin:18px 0 10px}p{margin:8px 0}
.lane{display:grid;grid-template-columns:31% 38% 31%;align-items:center;text-align:center;margin-bottom:5px}
.lane b{border:1px solid #d4e1ea;background:#f2f7fa;padding:7px;border-radius:6px}
.lane span{padding:2px;position:relative;color:#066d62;font-weight:600;font-size:14px;border-bottom:2px solid currentColor}
.lane span:after{content:"";position:absolute;bottom:-6px;right:0;border-left:9px solid currentColor;border-top:5px solid transparent;border-bottom:5px solid transparent}
.pwr span{color:#af5e12}.gnd span{color:#647486}aside{margin:12px 0;padding:10px 15px;background:#fff1d8;color:#784509;border-left:4px solid #ec9e39}
table{border-collapse:collapse;width:100%;font-size:13px}td{border-bottom:1px solid #d6e2e9;padding:7px;vertical-align:top}tr:first-child{background:#153951;color:#fff;font-weight:bold}
tr:nth-child(even){background:#eef5f8}tr{break-inside:avoid}
@media print{@page{size:A4 portrait;margin:10mm}body{background:white;font-size:11px;print-color-adjust:exact}main{padding:0;margin:0;break-before:page}main:first-child{break-before:auto}header{font-size:16px}header small,.lane span{font-size:10px}td{padding:4px}table{font-size:10px}.lane b{padding:4px}h2{margin:10px 0 6px;font-size:14px}}
@media screen and (max-width:730px){main{padding:10px}.lane b,.lane span{font-size:11px}header{font-size:16px}table{font-size:10px;overflow-wrap:anywhere}}
</style><main><header>凌渊计划　母机接线图<small>B02　/　ELRS 2.4 GHz</small></header>
<aside>仅限断桨、无执行器台架。先拔下 Ranger 的 XT30，用示波器核对电平和极性。图中均为信号名，实物方向以各板丝印和原厂手册为准。</aside>
<h2>01　通道数据与总线监视</h2>"""
s+=lane("RP1 A　TX","R1　330 Ω　非反相","ESP　GPIO18 / J1-11")
s+=lane("ESP　GPIO17 / J1-10","反相 UART　400000","U1　2 / A")
s+=lane("U1　4 / Y","R5　330 Ω","Ranger　JR / CRSF")
s+=lane("JR / CRSF　总线侧","R6　47 kΩ 下拉至 GND","U2　2 / A")
s+=lane("U2　4 / Y","总线空闲检测","ESP　GPIO6 / J1-6")
s+=lane("U2　4 / Y","不替换 GPIO6　·　并接回读","ESP　GPIO16 / J1-9")
s+=lane("传感器 R15　TX + GND","子机传感器数据　420000","RP1 B　RX + GND")
s+=lane("ESP　GPIO15 / J1-8","R7　330 Ω　非反相","RP1 A　RX")
s+=lane("U2　1 / OE","常使能","信号 GND","gnd")
s+="<h2>02　双刀常开按钮 SW1　·　同时闭合两组触点</h2>"
s+=lane("ESP　GPIO4 / J1-4","SW1-A　按下接地","GND","gnd")
s+=lane("ESP　GPIO5 / J1-5","SW1-B　按下导通","U1　1 / OE")
s+=lane("3V3","R2、R3、R4 各 10 kΩ 上拉","GPIO4、GPIO5、U1-1","pwr")
s+="<p>三个节点分别用一只电阻，不能短接在一起。松手时 U1-1 被 R4 拉高，输出呈高阻。按钮切断数据驱动，不能代替发射模块断电。</p><h2>03　独立供电与公共参考地</h2>"
s+=lane("ESP 3V3 / J1-1","各配 100 nF 至 3 脚","U1、U2　5 / VCC","pwr")
s+=lane("ESP GND / J1-22","与 RP1 A、JR GND 共参考","U1、U2　3 / GND","gnd")
s+=lane("独立 5 V A、B 两路","各自接 5V 和 GND","两只 RP1","pwr")
s+=lane("独立限流 8 V 候选","保险与急停　核实正负","Ranger　XT30","pwr")
s+="<aside>U1、U2 使用 SN74LVC1G125DBVR。JR 仓正电源和 NC 均不接。ESP 的 GPIO15、GPIO16 留空。子机 RX 只接独立遥测源，禁止连接执行器。</aside></main>"
s+='<main><header>凌渊计划　OpenHD 双跳<small>B02　/　一个子机下行</small></header><h2>01　四个无线节点</h2>'
s+=lane("子机　Air A","第一跳　无线对 A","母机　Ground A")
s+=lane("母机　Ground A","板间视频与遥测　见下","母机　Air B")
s+=lane("母机　Air B","第二跳　无线对 B","地面　Ground B")
s+="<h2>02　视频数据</h2>"
s+=lane("子机 CSI 相机","H.264　PT 96","Air A")
s+=lane("Ground A　127.0.0.1:5600","openhd_hop.py ground","192.168.241.1:18561")
s+=lane("母机 A　eth0","Cat5e 专线　/30","母机 B　eth0")
s+=lane("192.168.241.2:18560","openhd_hop.py air","Air B　127.0.0.1:5500")
s+=lane("Ground B　127.0.0.1:5600","同机播放器或只读网关","画面与时间标记")
s+="<h2>03　只读数字遥测　·　3.3 V TTL，115200 8N1</h2>"
s+=lane("飞控 TELEM TX、GND","仅下行","V07-C RXD、GND → 子 Air A")
s+=lane("Ground A　UDP 14550","SYSID 与帧过滤","V07-A　TXD、GND")
s+=lane("V07-A　TXD、GND","两根线　TXD → RXD","V07-B　RXD、GND")
s+=lane("V07-B　USB","由 Air B 飞控输入口独占","Air B　FC_UART_CONN")
s+=lane("Ground B　UDP 14550","核对飞控 SYSID 及组件 1","只读地面站")
s+="<aside>不接 VCC、5V、反向数据和流控线。母机两张无线网卡归不同主机，直连网线只载视频，禁止共享路由。每对无线链路独立核验后再并发。实机与空口均待测。</aside></main>"
for filename,title in [("接线表.csv","逐线复核"),("BOM.csv","设备清单")]:
    s+=f'<main><header>凌渊计划　{title}<small>B02　/　台架试验</small></header>'+table(filename)+'</main>'
(root/'台架接线图.html').write_text(s+'</html>',encoding='utf8')
