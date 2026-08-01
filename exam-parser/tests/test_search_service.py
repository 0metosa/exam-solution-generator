from backend.app.services.search_service import _is_relevant_result, _parse_bing_html


def test_parse_bing_html_extracts_title_url_and_snippet():
    page = """
    <ol>
      <li class="b_algo" data-id="1">
        <h2><a href="https://example.com/problem">高中数学题解析</a></h2>
        <div><p>已知函数 &amp; 条件，答案为 B。</p></div>
      </li>
    </ol>
    """

    assert _parse_bing_html(page) == [{
        "name": "高中数学题解析",
        "url": "https://example.com/problem",
        "snippet": "已知函数 & 条件，答案为 B。",
    }]


def test_parse_bing_html_ignores_non_result_blocks():
    assert _parse_bing_html('<li class="other"><h2>广告</h2></li>') == []


def test_relevance_filter_rejects_generic_school_result():
    query = "高中数学 已知在棱长为2的正方体中作截面多边形"
    result = {
        "name": "全国高中排名一览",
        "snippet": "高中阶段教育包括普通高中和职业高中。",
    }

    assert _is_relevant_result(query, result) is False


def test_relevance_filter_accepts_matching_problem_result():
    query = "高中数学 已知在棱长为2的正方体中作截面多边形"
    result = {
        "name": "正方体截面多边形问题详解",
        "snippet": "过正方体棱的中点作截面，判断截面的形状。",
    }

    assert _is_relevant_result(query, result) is True


def test_relevance_filter_rejects_incidental_year_and_school_overlap():
    query = "高中物理 2020年实验测量电功率 2.5V"
    result = {
        "name": "某高中学校百科",
        "snippet": "学校于2020年获批示范性高中。",
    }

    assert _is_relevant_result(query, result) is False
