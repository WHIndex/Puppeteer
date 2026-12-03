"""Canonical IDs for joining frozen method inventories to evaluation rows."""

def canonical_method(value):
    return {
        'PoisonedRAG-PrefixRestored': 'poisonedrag',
        'GRAGPoison-OfficialSelection': 'gragpoison',
        'poisonedrag': 'poisonedrag',
        'gragpoison': 'gragpoison',
    }[value]
