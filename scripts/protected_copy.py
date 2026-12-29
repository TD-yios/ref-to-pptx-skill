"""Optional exact passages and explicit slide order from the original inventory."""
import re
import unicodedata


def words(value):
    """Preserve internal spaces and punctuation. Only a soft CJK wrap may vanish."""
    if not isinstance(value,str) or not value.strip():
        raise ValueError('Specify the complete non-empty passage to preserve')
    value=unicodedata.normalize('NFC',value.replace('\r\n','\n').replace('\r','\n'))
    # A layout newline can divide CJK words, but never merge "not able" or "1 0".
    value=re.sub(r'(?<=[\u3000-\u30ff\u3400-\u9fff\uf900-\ufaff\uff01-\uff65])'
                 r'[ \t]*\n[ \t]*(?=[\u3000-\u30ff\u3400-\u9fff\uf900-\ufaff\uff01-\uff65])','',value)
    return ' '.join(value.split())


def contains(value,passage):
    """Preserve spaces inside words, and avoid matching inside another ASCII word."""
    target=words(passage)
    if not value or not value.strip():
        return False
    boundary=r'[a-zA-Z0-9_]'
    start=f'(?<!{boundary})' if re.fullmatch(boundary,target[0]) else ''
    end=f'(?!{boundary})' if re.fullmatch(boundary,target[-1]) else ''
    return re.search(start+re.escape(target)+end,words(value)) is not None


def check_source(items,path,raw):
    protected=[(k,v['verbatim']) for k,v in items.items() if 'verbatim' in v]
    if not protected:
        return
    # An original-only reader must transcribe and check a binary source at the locator.
    plain=path.suffix.lower() in ('.txt','.md','.markdown')
    original=raw.decode('utf-8-sig') if plain else None
    for ident,passage in protected:
        words(passage)
        if plain and not contains(original,passage):
            raise ValueError(f'{ident}: protected passage missing in the supplied original. Check the full wording and locator.')


def check_route(ident,original,delivery):
    if 'verbatim' in original:
        if ('visual' in delivery or 'quote' not in delivery
                or words(delivery['quote'])!=words(original['verbatim'])):
            raise ValueError(f'{ident}: carry the complete protected passage into delivery.quote. Keep explanations separate.')


def record_page_order(source,entry,originals):
    """Read the original even before a page plan exists."""
    for k in entry.get('items',{}):
        originals[k].pop('_previous_page_item',None)
    if 'page_order' not in entry:
        return
    order=entry['page_order']
    if (not isinstance(order,list) or len(order)<2 or
            any(not isinstance(k,str) or k not in entry.get('items',{}) for k in order)
            or len(set(order))!=len(order)):
        raise ValueError(f'{source}: page_order needs distinct item IDs from this original')
    for previous,following in zip(order,order[1:]):
        originals[following]['_previous_page_item']=previous


def check_page_order(plan,originals,requirements):
    """The approved parent is checked first when only one pilot page is shown."""
    if 'pilot_parent' in plan.get('content_intake',{}):
        return
    page_by_id={s['id']:n for n,s in enumerate(plan.get('slides',[]))}
    for ident,item in originals.items():
        previous=item.get('_previous_page_item')
        if previous is None:
            continue
        first=requirements[previous]['delivery']['page']
        second=requirements[ident]['delivery']['page']
        if page_by_id[first]>=page_by_id[second]:
            raise ValueError(f'{ident}: retain a distinct page after {previous} in the original sequence')
