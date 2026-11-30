"""用 2026-11-21 在浏览器实际抓到的数据（节选）生成离线测试样本，模拟各平台真实的页面结构"""
import json, pathlib
D = pathlib.Path(__file__).parent / "fixtures"; D.mkdir(exist_ok=True)

pchome = {"TotalPage": 42, "Prods": [
 {"Id":"DMAGRL-A900I2ZY6","Name":"Glolux 6.2L透視智能氣炸鍋 經典奶茶 AF-6201","Price":1411,"OriginPrice":1980,"ratingValue":4.8,"reviewCount":150,"PicB":"/items/a.jpg"},
 {"Id":"DMAGQB-A900J546J","Name":"Arlink 小資租屋首選 2L輕巧美型旋鈕氣炸鍋 AF-205(露營可用/小炸鍋/小氣炸鍋/炸鍋/小型氣炸鍋)","Price":891,"OriginPrice":891,"ratingValue":5,"reviewCount":13},
 {"Id":"DMAG5E-A900HUNSK","Name":"Xiaomi 小米 智慧氣炸鍋 4.5L","Price":1611,"OriginPrice":1611,"ratingValue":4.9,"reviewCount":143},
 {"Id":"DMAC0E-A900I6WNL","Name":"PHILIPS 飛利浦 星樂視透視海星氣炸鍋4.2L(NA221黑)","Price":4490,"OriginPrice":4490,"ratingValue":4.9,"reviewCount":113},
 {"Id":"DMAGNZ-A900J5ZJL","Name":"Arlink 6L黑白大廚可視氣炸鍋 AF-808 (懶人料理/玻璃透視氣炸鍋/免掀蓋監看/大容量氣炸鍋/料理0失敗/減","Price":1602,"OriginPrice":1602,"ratingValue":4.9,"reviewCount":14},
 {"Id":"DMAC0E-A900J5TC3","Name":"PHILIPS 飛利浦 旋鈕式海星氣炸鍋3.2L-黑皮小星(NA110)","Price":2990,"OriginPrice":2990,"ratingValue":5,"reviewCount":48},
 {"Id":"DMAC0E-A900I6WN3","Name":"PHILIPS 飛利浦 星樂視透視海星氣炸鍋6.2L(NA231)","Price":5811,"OriginPrice":6490,"ratingValue":5,"reviewCount":53},
 {"Id":"DMAC0E-A900ITEY0","Name":"PHILIPS 飛利浦 星視界透視海星氣炸鍋4.2L(NA322/00)","Price":5990,"OriginPrice":6490,"ratingValue":4.8,"reviewCount":56},
 {"Id":"DMAG5E-A900K9RDG","Name":"Panasonic 國際牌 4L多功能氣炸鍋 NF-HC100","Price":1580,"OriginPrice":1580,"ratingValue":None,"reviewCount":None},
 {"Id":"DMAGWP-A900K1MRG","Name":"Xiaomi 小米 米家智慧蒸汽氣炸鍋 7L(蒸氣烤箱/蒸炸蒸煮/氣炸烤箱/7L氣炸鍋/米家APP)","Price":4111,"OriginPrice":4111,"ratingValue":4.8,"reviewCount":10},
 {"Id":"DMAGQB-A900I9NZU","Name":"THOMSON 湯姆盛 2L 輕巧唯美氣炸鍋 TM-SAT28A 烤箱 小資 租屋 健康餐 送禮 奶茶色 濾油架 不沾鍋","Price":940,"OriginPrice":990,"ratingValue":4.9,"reviewCount":34},
 {"Id":"DMAGOA-1900HDXON","Name":"TATUNG 大同 7.6L氣炸鍋(TOT-F76EA)","Price":2490,"OriginPrice":2490,"ratingValue":4.9,"reviewCount":30},
]}
(D/"pchome.json").write_text(json.dumps(pchome, ensure_ascii=False), encoding="utf-8")

momo_goods = [
 ("13584174","【Arlink】AF-205 2L輕巧美型 氣炸鍋 迷你氣炸鍋 小型氣炸鍋 (小油炸鍋/空氣炸鍋/氣炸內鍋/炸鍋/氣炸","891","$$1,480","4.7","(180)","總銷量>1,000",True),
 ("13823813","【Arlink】黑白大廚 氣炸鍋 AF-808 6公升 透視 玻璃氣炸鍋 (氣炸鍋配件/氣炸內鍋/汽炸鍋/炸鍋/氣炸)","1512","$$2,280","","","總銷量>1,000",True),
 ("13575021","【Philips 飛利浦】星樂視透視海星氣炸鍋4.2L_NA221_黑白兩色任選","4490","$$6,490","4.9","(1,194)","總銷量>1萬",False),
 ("12694615","【Electrolux 伊萊克斯】5公升觸控式氣炸鍋(E6AF1-520K)","1611","$$5,990","4.8","(3,266)","總銷量>3萬",False),
 ("14620505","【小米】官方旗艦館 Xiaomi 氣炸鍋 6.5L(白色/黑色)","1911","$$2,399","4.9","(74)","總銷量>500",False),
 ("15037826","【Panasonic 國際牌】觸控式美型氣炸鍋 NF-HC100","1580","$$3,990","5.0","(24)","總銷量>100",False),
 ("13786652","【Philips 飛利浦】星視界透視海星氣炸鍋4.2L_NA322/00","5990","$$8,990","4.9","(421)","總銷量>3,000",False),
 ("14370503","【Philips 飛利浦】旋鈕海星氣炸鍋3.2L_黑皮小星_NA110","2990","$$5,490","4.9","(214)","總銷量>3,000",False),
 ("13584174","【Arlink】AF-205 2L輕巧美型 氣炸鍋 迷你氣炸鍋 小型氣炸鍋 (小油炸鍋/空氣炸鍋/氣炸內鍋/炸鍋/氣炸","891","$$1,480","4.7","(180)","總銷量>1,000",False),
 ("13396727","【小米】智慧氣炸鍋 4.5L(原廠公司貨/含一年保固/米家APP/線上食譜)","1611","$$2,199","4.8","(226)","總銷量>3,000",False),
]
goods = [{"goodsCode":c,"goodsName":n,"goodsPrice":"$$"+p,"SALE_PRICE":p,"goodsPriceOri":o,"rating":r,"ratingTimes":t,
          "totalSalesInfo":{"text":s},"isAdGoods":ad,"imgUrl":""} for c,n,p,o,r,t,s,ad in momo_goods]
payload = '1:{"x":1}\n2:["$","div",null,{"data":{"categoryList":[],"goodsInfoList":' + json.dumps(goods, ensure_ascii=False) + ',"maxPage":18}}]\n'
# 真实页面会把 RSC 数据切成多段 push，这里也切开，测试拼接逻辑
cut = len(payload)//2
chunks = [payload[:cut], payload[cut:]]
html = "<html><body><div>momo</div>" + "".join(
    "<script>self.__next_f.push([1," + json.dumps(c, ensure_ascii=False) + "])</script>" for c in chunks) + "</body></html>"
(D/"momo.html").write_text(html, encoding="utf-8")

y = [
 ("40324450","小米 米家智慧蒸汽氣炸鍋 7L 官方旗艦館","4111.0","4999.0","12144708"),
 ("38781754","小米 Xiaomi 氣炸鍋 6.5L  官方旗艦館","1911.0","2399.0","11850053"),
 ("38457438","小米 Xiaomi 智慧氣炸鍋 6.5L 白色 官方旗艦館","2511.0","2999.0","11782279"),
 ("36963916","【Philips 飛利浦】星樂視透視海星氣炸鍋4.2L_NA221(黑白兩色任選)","4490.0","5990.0","11476546"),
 ("38359710","【Philips 飛利浦】新品上市 旋鈕海星氣炸鍋3.2L_黑皮小星(NA110)","2990.0","5490.0","11761913"),
 ("39344271","THOMSON 2L 輕巧唯美氣炸鍋 TM-SAT28A(小資 租屋 健康餐 送禮 濾油架 不沾鍋 安全斷電)","899.0","1990.0","11964577"),
 ("37084560","【Philips 飛利浦】星樂視透視海星氣炸鍋6.2L_NA231","6490.0","7190.0","11500965"),
 ("32339528","TATUNG 大同 7.6L氣炸鍋(TOT-F76EA)(Y)","2490.0","2990.0","10567866"),
 ("37639678","【Philips 飛利浦】星視界透視海星氣炸鍋4.2L_NA322","6490.0","8990.0","11619962"),
 ("38098948","Glolux 6.2L透視智能氣炸鍋","1680.0","1990.0","11709872"),
]
hits = [{"ec_productno":a,"ec_title":b,"ec_price":c,"ec_listprice":d,"ec_storename":"自營","ec_global_rating":"","ec_rating_count":"",
         "ec_item_url":f"https://tw.buy.yahoo.com/gdsale/gdsale.asp?gdid={g}","ec_image":""} for a,b,c,d,g in y]
iso = {"pjaxLoading": False, "search": {"searched": True, "ecsearch": {"hits": hits}}}
(D/"yahoo.html").write_text('<html><head><script type="mime/invalid" id="isoredux-data">' + json.dumps(iso, ensure_ascii=False)
                            + '</script></head><body></body></html>', encoding="utf-8")

shopee = {"data":{"productOfferV2":{"nodes":[
 {"itemId":1,"productName":"Arlink AF-205 2L 氣炸鍋","price":"860","priceMin":"860","priceMax":"860","commissionRate":"0.05","sales":320,"ratingStar":"4.9","shopName":"x","imageUrl":"","productLink":"https://shopee.tw/p1","offerLink":"https://s.shopee.tw/aff1"}],
 "pageInfo":{"page":1,"limit":20,"hasNextPage":False}}}}
(D/"shopee.json").write_text(json.dumps(shopee, ensure_ascii=False), encoding="utf-8")
print("fixtures ok")
