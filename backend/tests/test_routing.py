from app.ai.routing import embedding, score_pair

def test_embedding_has_expected_dimensions_and_norm():
    vector=embedding("merchant cashback payments")
    assert len(vector)==384
    assert abs(sum(v*v for v in vector)-1)<1e-5

def test_relevance_ranking_prefers_matching_interest():
    post="UPI merchant cashback partnership for food delivery customers"
    matching=score_pair(post,"UPI payments, merchant partnerships, cashback campaigns")
    unrelated=score_pair(post,"automotive dealerships and vehicle manufacturing")
    assert matching>unrelated

def test_unrelated_agent_below_configured_cutoff():
    assert score_pair("food delivery cashback UPI payments","automotive dealerships vehicle manufacturing")<0.20
